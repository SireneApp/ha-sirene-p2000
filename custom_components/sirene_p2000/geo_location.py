"""Meldingen op de kaart van Home Assistant: één punt per melding, weg na de ingestelde tijd (max MAX_ON_MAP)."""
from __future__ import annotations

from datetime import timedelta

from homeassistant.components.geo_location import DOMAIN as GEO_DOMAIN, GeolocationEvent
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_call_later
from homeassistant.util.location import distance

from .const import CONF_ACTIVE_MIN, CONF_AREA, CONF_MAP, AREA_NL, DEFAULT_ACTIVE_MIN, DOMAIN, MAX_ON_MAP, signal_new
from .entity import ATTRIBUTION

ICONS = {"BRANDWEER": "mdi:fire-truck", "AMBULANCE": "mdi:ambulance", "POLITIE": "mdi:police-badge",
         "MMT": "mdi:helicopter", "KNRM": "mdi:lifebuoy"}


@callback
def _forget_registered(hass: HomeAssistant, entry) -> None:
    """Tot en met 1.2.2 kreeg elk punt een vaste plek in het entiteitenregister; ruim die op."""
    registry = er.async_get(hass)
    for e in er.async_entries_for_config_entry(registry, entry.entry_id):
        if e.domain == GEO_DOMAIN and e.unique_id.startswith(f"{entry.entry_id}_msg_"):
            registry.async_remove(e.entity_id)


async def async_setup_entry(hass: HomeAssistant, entry, add) -> None:
    _forget_registered(hass, entry)
    opts = {**entry.data, **entry.options}
    if not opts.get(CONF_MAP, opts.get(CONF_AREA) != AREA_NL):
        return
    minutes = int(opts.get(CONF_ACTIVE_MIN) or DEFAULT_ACTIVE_MIN)
    shown: list[MessagePoint] = []

    @callback
    def new(msg: dict) -> None:
        loc = msg.get("location") or {}
        if loc.get("lat") is None or loc.get("lon") is None:
            return
        while len(shown) >= MAX_ON_MAP:
            shown.pop(0).remove()
        point = MessagePoint(hass, msg)
        shown.append(point)
        add([point])

        @callback
        def expire(_now) -> None:
            if point in shown:
                shown.remove(point)
                point.remove()
        point.cancel = async_call_later(hass, timedelta(minutes=minutes), expire)

    entry.async_on_unload(async_dispatcher_connect(hass, signal_new(entry.entry_id), new))

    @callback
    def cleanup() -> None:
        for point in shown:
            if point.cancel:
                point.cancel()
        shown.clear()
    entry.async_on_unload(cleanup)


class MessagePoint(GeolocationEvent):
    # Bewust geen unique_id: een punt leeft hooguit een paar uur en hoort niet in het entiteitenregister. Achteraf
    # verwijderen is niet genoeg, want het register bewaart verwijderde entiteiten zolang het item bestaat.
    _attr_should_poll = False
    _attr_source = DOMAIN
    _attr_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_attribution = ATTRIBUTION

    def __init__(self, hass: HomeAssistant, msg: dict) -> None:
        loc = msg["location"]
        self._attr_name = f"{msg.get('service_label') or 'P2000'} {msg.get('city') or ''}".strip()
        self._attr_latitude, self._attr_longitude = loc["lat"], loc["lon"]
        d = distance(hass.config.latitude, hass.config.longitude, loc["lat"], loc["lon"])
        self._attr_distance = round(d / 1000, 1) if d is not None else None
        self._attr_icon = ICONS.get(str(msg.get("service")), "mdi:alarm-light")
        self._attr_extra_state_attributes = {"text": msg.get("text"), "priority": msg.get("priority"),
                                             "time": msg.get("time"), "incident_id": msg.get("incident_id")}
        self.cancel = None

    @callback
    def remove(self) -> None:
        if self.cancel:
            self.cancel()
        if self.hass:
            self.hass.async_create_task(self.async_remove(force_remove=True))
