"""Sirene P2000: P2000-meldingen in Home Assistant via de Sirene Open API.

Pollt /open/v1/messages?since_id= elke 15 s. Elke nieuwe melding wordt een event `sirene_p2000_melding` (voor
automaties) en de sensor 'Laatste melding' toont de nieuwste.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SireneAuthError, SireneClient, SireneError
from .const import (AREA_CITY, AREA_RADIUS, AREA_REGIONS, CONF_AREA, CONF_CITY, CONF_KEY, CONF_LAT, CONF_LON,
                    CONF_MAX_LEVEL, CONF_RADIUS, CONF_REGIONS, CONF_SERVICES, DOMAIN, EVENT, SCAN_SECONDS)

log = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR]


def filters_of(hass: HomeAssistant, opts: dict) -> list[tuple[str, object]]:
    """Instellingen → API-filters. Zonder 'area' (1.0.0) gelden alle ingevulde filters, met de HA-thuislocatie."""
    out: list[tuple[str, object]] = []
    area = opts.get(CONF_AREA)
    for r in opts.get(CONF_REGIONS) or []:
        if area in (None, AREA_REGIONS):
            out.append(("region", int(r)))
    for s in opts.get(CONF_SERVICES) or []:
        out.append(("service", str(s).upper()))
    if opts.get(CONF_MAX_LEVEL) and int(opts[CONF_MAX_LEVEL]) < 9:
        out.append(("max_level", int(opts[CONF_MAX_LEVEL])))
    if opts.get(CONF_CITY) and area in (None, AREA_CITY):
        out.append(("city", opts[CONF_CITY]))
    if opts.get(CONF_RADIUS) and area in (None, AREA_RADIUS):
        lat = opts.get(CONF_LAT) or hass.config.latitude
        lon = opts.get(CONF_LON) or hass.config.longitude
        out += [("lat", round(lat, 5)), ("lon", round(lon, 5)), ("radius_km", float(opts[CONF_RADIUS]))]
    return out


class SireneCoordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, log, name=DOMAIN, config_entry=entry, update_interval=timedelta(seconds=SCAN_SECONDS))
        self.client = SireneClient(async_get_clientsession(hass), entry.data[CONF_KEY])
        self.filters = filters_of(hass, {**entry.data, **entry.options})
        self.entry_id, self.area_name = entry.entry_id, entry.title
        self.last_id: int | None = None
        self.latest: dict | None = None

    async def _async_update_data(self) -> dict:
        try:
            if self.last_id is None:   # eerste keer: alleen de nieuwste als stand, geen oude events afvuren
                data = await self.client.messages(self.filters, None, limit=1)
                msgs = data.get("messages") or []
                self.latest = msgs[0] if msgs else None
                self.last_id = data.get("last_id") or (msgs[0]["id"] if msgs else 0)
                return {"latest": self.latest, "attribution": data.get("attribution")}
            data = await self.client.messages(self.filters, self.last_id)
        except SireneAuthError as e:
            raise ConfigEntryAuthFailed(str(e)) from e
        except SireneError as e:
            raise UpdateFailed(str(e)) from e
        for m in data.get("messages") or []:   # oudste eerst
            self.hass.bus.async_fire(EVENT, {**m, "config_entry_id": self.entry_id, "area_name": self.area_name})
            self.latest = m
        self.last_id = data.get("last_id") or self.last_id
        return {"latest": self.latest, "attribution": data.get("attribution")}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coord = SireneCoordinator(hass, entry)
    await coord.async_config_entry_first_refresh()
    entry.runtime_data = coord
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
