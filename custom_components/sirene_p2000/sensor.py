"""Sensoren: 'Laatste melding' (tekst + plek, afstand, richting) en 'Lopend incident' (status, eenheden, verloop)."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import signal_incident
from .entity import SireneEntity, message_attributes


async def async_setup_entry(hass: HomeAssistant, entry, add: AddEntitiesCallback) -> None:
    coord = entry.runtime_data
    add([LatestSensor(coord, entry), IncidentSensor(coord, entry)])


class LatestSensor(CoordinatorEntity, SireneEntity, SensorEntity):
    _attr_icon = "mdi:alarm-light"

    def __init__(self, coord, entry) -> None:
        CoordinatorEntity.__init__(self, coord)
        SireneEntity.__init__(self, entry, "latest")

    @property
    def native_value(self) -> str | None:
        m = self.coordinator.latest
        return (m.get("text") or "")[:255] if m else None

    @property
    def extra_state_attributes(self) -> dict:
        return message_attributes(self.coordinator.latest)


class IncidentSensor(SireneEntity, SensorEntity):
    """Het laatst bijgewerkte gevolgde incident. Waarde = kop (bijv. 'Woningbrand'), attributen = de rest."""
    _attr_icon = "mdi:fire-truck"
    _attr_should_poll = False

    def __init__(self, coord, entry) -> None:
        super().__init__(entry, "incident")
        self.coord = coord

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, signal_incident(self.coord.entry_id), self._update))

    @callback
    def _update(self, _data) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> str | None:
        s = self.coord.tracker.current if self.coord.tracker else None
        return (s.get("headline") or "")[:255] if s else None

    @property
    def extra_state_attributes(self) -> dict:
        s = dict(self.coord.tracker.current or {}) if self.coord.tracker else {}
        s["tracked"] = sorted(self.coord.tracker.tracked) if self.coord.tracker else []
        return s
