"""Incidenten volgen: verloop (opschaling, heli, vertrek/aankomst, ingetrokken, …) als events en een sensor.

Elk incident van een nieuwe melding in het gebied wordt INCIDENT_HOURS gevolgd (na de laatste nieuwe verloopregel).
Elke INCIDENT_POLL_SECONDS haalt het item /incidents/{id} op; meerdere items delen één ophaling per incident
(hass.data cache). Bij het begin van het volgen tellen bestaande regels als gezien; daarna wordt elke nieuwe regel
een event `sirene_p2000_update` en een trigger op de event-entiteit 'Incident-update'. Regels van het soort
'melding' slaan we over: die kwamen al binnen als `sirene_p2000_melding`.
"""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval

from .api import SireneError
from .const import (DOMAIN, EVENT_UPDATE, INCIDENT_HOURS, INCIDENT_POLL_SECONDS, MAX_TRACKED, UPDATE_TYPES,
                    signal_incident)

log = logging.getLogger(__name__)


def _cache(hass: HomeAssistant) -> dict:
    return hass.data.setdefault(DOMAIN, {}).setdefault("incident_cache", {})


async def fetch_incident(hass: HomeAssistant, client, iid: int) -> dict:
    """Eén ophaling per incident per minuut, gedeeld tussen items."""
    cache = _cache(hass)
    hit = cache.get(iid)
    if hit and time.monotonic() - hit[0] < INCIDENT_POLL_SECONDS - 5:
        return hit[1]
    data = await client.incident(iid)
    cache[iid] = (time.monotonic(), data)
    for k in [k for k, (t, _) in cache.items() if time.monotonic() - t > 3600]:
        cache.pop(k, None)
    return data


def summary(data: dict) -> dict:
    """Het antwoord van /incidents/{id} → de attributen van de sensor 'Lopend incident'."""
    inc = data.get("incident") or {}
    ctx = data.get("context") or {}
    status = ctx.get("status") or {}
    wd = status.get("withdrawn")
    timeline = ctx.get("timeline") or []
    heli = [r for r in timeline if r.get("category") == "heli"]
    all_units = ctx.get("units") or []
    units = [{k: u.get(k) for k in ("discipline", "label", "call_sign", "station")} for u in all_units[:30]]
    loc = inc.get("location") or {}
    return {
        "incident_id": inc.get("id"),
        "headline": ctx.get("headline") or inc.get("title"),
        "summary": (ctx.get("summary") or "")[:1000] or None,
        "status": "ingetrokken" if wd and wd.get("full") else ("lopend" if status.get("ongoing") else "afgerond"),
        "grip": ctx.get("grip"), "scale": ctx.get("scale"), "big": ctx.get("big"),
        "city": inc.get("city"), "street": inc.get("street"),
        "latitude": loc.get("lat"), "longitude": loc.get("lon"),
        "started_at": inc.get("started_at"), "last_update": inc.get("last_update"),
        "message_count": inc.get("message_count"),
        "services": (ctx.get("services") or [])[:10],
        "units": units, "unit_count": len(all_units),
        "heli": heli[-1].get("title") if heli else None,
        "timeline": [{k: r.get(k) for k in ("time", "category", "title", "detail")} for r in timeline[-12:]],
        "news": [{k: n.get(k) for k in ("title", "source", "url")} for n in (ctx.get("news") or [])[:5]],
    }


class IncidentTracker:
    def __init__(self, hass: HomeAssistant, coord) -> None:
        self.hass, self.coord = hass, coord
        self.tracked: dict[int, dict] = {}     # id → {"seen": set, "until": float, "summary": dict, "grip": ...}
        self.current: dict | None = None        # het laatst bijgewerkte incident (sensor)
        self.updates = 0
        self._unsub = None

    def start(self) -> None:
        self._unsub = async_track_time_interval(self.hass, self._tick, timedelta(seconds=INCIDENT_POLL_SECONDS),
                                                name=f"{DOMAIN} incidenten")

    def stop(self) -> None:
        if self._unsub:
            self._unsub()

    @callback
    def follow(self, msg: dict) -> None:
        """Nieuwe melding: haar incident gaan volgen (of de volgtijd verlengen)."""
        iid = msg.get("incident_id")
        if not isinstance(iid, int) or isinstance(iid, bool) or iid <= 0:
            return
        if iid in self.tracked:
            self.tracked[iid]["until"] = time.time() + INCIDENT_HOURS * 3600
            return
        if len(self.tracked) >= MAX_TRACKED:
            del self.tracked[min(self.tracked, key=lambda k: self.tracked[k]["until"])]
        self.tracked[iid] = {"seen": None, "until": time.time() + INCIDENT_HOURS * 3600, "summary": None, "grip": None}
        self.hass.async_create_task(self._refresh(iid), eager_start=False)

    async def _tick(self, _now=None) -> None:
        for iid in list(self.tracked):
            if time.time() > self.tracked[iid]["until"]:
                del self.tracked[iid]
                continue
            await self._refresh(iid)

    async def _refresh(self, iid: int) -> None:
        t = self.tracked.get(iid)
        if t is None:
            return
        try:
            data = await fetch_incident(self.hass, self.coord.client, iid)
        except SireneError as e:
            log.debug("incident %s niet opgehaald: %s", iid, e)
            return
        ctx = data.get("context") or {}
        rows = ctx.get("timeline") or []
        s = summary(data)
        first = t["seen"] is None
        if first:
            t["seen"] = {r.get("key") for r in rows}
            t["grip"] = s["grip"]
        else:
            fired: set[str] = set()
            for r in rows:
                if r.get("key") in t["seen"]:
                    continue
                t["seen"].add(r.get("key"))
                if r.get("category") == "melding":
                    continue
                self._fire(s, r)
                fired.add(r.get("category"))
            if s["grip"] and s["grip"] != t["grip"] and "opschaling" not in fired:
                self._fire(s, {"category": "opschaling", "kind": "grip", "title": f"GRIP {s['grip']}",
                               "time": s["last_update"], "key": f"grip-{s['grip']}"})
            t["grip"] = s["grip"]
        if s["status"] == "ingetrokken":
            t["until"] = min(t["until"], time.time() + 15 * 60)
        changed = t["summary"] != s
        t["summary"] = s
        if changed or first:
            self.current = s
            async_dispatcher_send(self.hass, signal_incident(self.coord.entry_id), None)

    @callback
    def _fire(self, s: dict, row: dict) -> None:
        cat = row.get("category") if row.get("category") in UPDATE_TYPES else "overig"
        t = self.tracked.get(s["incident_id"])
        if t:
            t["until"] = time.time() + INCIDENT_HOURS * 3600
        data = {"incident_id": s["incident_id"], "category": cat, "kind": row.get("kind"), "title": row.get("title"),
                "detail": row.get("detail"), "time": row.get("time"), "source": row.get("source"),
                "certainty": row.get("certainty"), "eta_at": row.get("eta_at"),
                "headline": s["headline"], "city": s["city"], "street": s["street"], "grip": s["grip"],
                "area_name": self.coord.area_name, "config_entry_id": self.coord.entry_id}
        self.updates += 1
        self.hass.bus.async_fire(EVENT_UPDATE, data)
        async_dispatcher_send(self.hass, signal_incident(self.coord.entry_id), data)
