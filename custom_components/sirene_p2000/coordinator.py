"""Ophalen en verdelen van meldingen.

Twee wegen naar binnen, met ontdubbeling op melding-id:
- pollen met since_id (elke 15 s, of elke 2 min als vangnet naast de webhook);
- de Sirene-webhook (push.py), die een melding ~6 s na ontvangst aflevert.
Elke nieuwe melding wordt een event `sirene_p2000_melding` en een dispatcher-signaal voor de entiteiten.
Na een herstart haalt het item in vanaf de laatst opgeslagen id; alleen meldingen jonger dan CATCH_UP_MINUTES worden
dan nog als event afgevuurd (oudere zouden automaties ten onrechte laten afgaan).
"""
from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timedelta, timezone

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import geo
from .api import SireneAuthError, SireneClient, SireneError, SireneRateLimit
from .const import (AREA_CITY, AREA_RADIUS, AREA_REGIONS, CATCH_UP_MINUTES, CONF_AREA, CONF_CAPCODES, CONF_CITY,
                    CONF_KEY, CONF_LAT, CONF_LON, CONF_MAX_LEVEL, CONF_RADIUS, CONF_REGIONS, CONF_SERVICES,
                    CONF_TYPES, DOMAIN, EVENT, SAFETY_SECONDS, SCAN_SECONDS, STORAGE_VERSION, signal_new)

log = logging.getLogger(__name__)


def parse_capcodes(text: str | list | None) -> list[str]:
    if isinstance(text, list):
        items = text
    else:
        items = (text or "").replace(";", ",").replace(" ", ",").split(",")
    return [c.strip() for c in items if c and c.strip()]


def filters_of(hass: HomeAssistant, opts: dict) -> list[tuple[str, object]]:
    """Instellingen → API-filters. Zonder 'area' (1.0.0) gelden alle ingevulde filters, met de HA-thuislocatie."""
    out: list[tuple[str, object]] = []
    area = opts.get(CONF_AREA)
    if area in (None, AREA_REGIONS):
        out += [("region", int(r)) for r in opts.get(CONF_REGIONS) or []]
    out += [("service", str(s).upper()) for s in opts.get(CONF_SERVICES) or []]
    out += [("type", t) for t in opts.get(CONF_TYPES) or []]
    out += [("capcode", c) for c in parse_capcodes(opts.get(CONF_CAPCODES))]
    if opts.get(CONF_MAX_LEVEL) and int(opts[CONF_MAX_LEVEL]) < 9:
        out.append(("max_level", int(opts[CONF_MAX_LEVEL])))
    if opts.get(CONF_CITY) and area in (None, AREA_CITY):
        out.append(("city", opts[CONF_CITY]))
    if opts.get(CONF_RADIUS) and area in (None, AREA_RADIUS):
        lat = opts.get(CONF_LAT) or hass.config.latitude
        lon = opts.get(CONF_LON) or hass.config.longitude
        out += [("lat", round(lat, 5)), ("lon", round(lon, 5)), ("radius_km", float(opts[CONF_RADIUS]))]
    return out


def hook_filter(filters: list[tuple[str, object]]) -> dict:
    """Dezelfde filters in de vorm van een webhookfilter (lijsten voor region/service/type/capcode)."""
    out: dict = {}
    for k, v in filters:
        if k in ("region", "service", "type", "capcode"):
            out.setdefault(k, []).append(v)
        else:
            out[k] = v
    return out


def _age_minutes(msg: dict) -> float:
    try:
        t = datetime.fromisoformat(str(msg.get("time")).replace("Z", "+00:00"))
    except ValueError:
        return 1e9
    return (datetime.now(timezone.utc) - t).total_seconds() / 60


class SireneCoordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, log, name=f"{DOMAIN} {entry.title}", config_entry=entry,
                         update_interval=timedelta(seconds=SCAN_SECONDS))
        opts = {**entry.data, **entry.options}
        self.client = SireneClient(async_get_clientsession(hass), entry.data[CONF_KEY])
        self.filters = filters_of(hass, opts)
        self.entry_id, self.area_name = entry.entry_id, entry.title
        self.origin = ((opts.get(CONF_LAT), opts.get(CONF_LON)) if opts.get(CONF_AREA) == AREA_RADIUS
                       and opts.get(CONF_LAT) is not None else (hass.config.latitude, hass.config.longitude))
        self.store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self.poll_id: int | None = None      # cursor voor pollen (los van push, zodat een gemiste push alsnog komt)
        self.latest: dict | None = None
        self.seen: deque[int] = deque(maxlen=1000)
        self._seen_set: set[int] = set()
        self.push_active = False
        self.push_error: str | None = None
        self.rate_limited_until: datetime | None = None
        self.received = {"poll": 0, "push": 0, "catch_up": 0}
        self.tracker = None                  # IncidentTracker (incidents.py), gezet in async_setup_entry
        self.options_snapshot: tuple | None = None

    # ---------- verwerken ----------

    def annotate(self, msg: dict) -> dict:
        return {**msg, **geo.where(self.origin, msg), "area_name": self.area_name, "config_entry_id": self.entry_id}

    @callback
    def _accept(self, msg: dict, fire: bool, via: str) -> bool:
        mid = msg.get("id")
        if not isinstance(mid, int) or isinstance(mid, bool) or mid in self._seen_set:
            return False
        if len(self.seen) == self.seen.maxlen:
            self._seen_set.discard(self.seen[0])
        self.seen.append(mid)
        self._seen_set.add(mid)
        m = self.annotate(msg)
        if self.latest is None or mid >= (self.latest.get("id") or 0):
            self.latest = m
        if fire:
            self.received[via] += 1
            self.hass.bus.async_fire(EVENT, m)
            async_dispatcher_send(self.hass, signal_new(self.entry_id), m)
            if self.tracker:
                self.tracker.follow(m)
        return True

    @callback
    def async_push(self, msg: dict) -> None:
        """Een melding van de webhook (push.py)."""
        if self._accept(msg, fire=_age_minutes(msg) <= CATCH_UP_MINUTES, via="push"):
            self.async_set_updated_data(self._data())

    def _data(self) -> dict:
        return {"latest": self.latest}

    # ---------- pollen ----------

    async def _async_setup(self) -> None:
        stored = await self.store.async_load() or {}
        self.poll_id = stored.get("poll_id")

    def _save(self) -> None:
        self.store.async_delay_save(lambda: {"poll_id": self.poll_id}, 10)

    async def _async_update_data(self) -> dict:
        try:
            if self.poll_id is None:   # eerste keer ooit: alleen de nieuwste als stand, geen oude events
                data = await self.client.messages(self.filters, None, limit=1)
                for m in data.get("messages") or []:
                    self._accept(m, fire=False, via="poll")
                self.poll_id = data.get("last_id") or 0
            else:
                catching_up = not self.seen
                data = await self.client.messages(self.filters, self.poll_id, limit=100)
                for m in data.get("messages") or []:   # oudste eerst
                    fire = _age_minutes(m) <= CATCH_UP_MINUTES   # oud = alleen bijwerken, geen event (ook na lange uitval)
                    self._accept(m, fire=fire, via="catch_up" if catching_up else "poll")
                self.poll_id = data.get("last_id") or self.poll_id
                if catching_up and self.latest is None:   # niets gemist: toon de nieuwste als stand
                    newest = await self.client.messages(self.filters, None, limit=1)
                    for m in newest.get("messages") or []:
                        self._accept(m, fire=False, via="poll")
        except SireneAuthError as e:
            raise ConfigEntryAuthFailed(str(e)) from e
        except SireneRateLimit as e:
            self.rate_limited_until = datetime.now(timezone.utc) + timedelta(seconds=e.retry_after)
            try:
                err = UpdateFailed(str(e), retry_after=e.retry_after)
            except TypeError:   # HA vóór retry_after: gewoon het volgende interval
                err = UpdateFailed(str(e))
            raise err from e
        except SireneError as e:
            raise UpdateFailed(str(e)) from e
        self.rate_limited_until = None
        self._save()
        return self._data()

    def set_push(self, active: bool, error: str | None = None) -> None:
        self.push_active, self.push_error = active, error
        self.update_interval = timedelta(seconds=SAFETY_SECONDS if active else SCAN_SECONDS)
