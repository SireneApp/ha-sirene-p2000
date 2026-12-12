"""Sensor 'Laatste melding': de tekst als staat, de rest als attributen (plek, dienst, prio, type, coördinaten)."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    add([LatestSensor(entry.runtime_data, entry)])


class LatestSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "latest"
    _attr_icon = "mdi:alarm-light"

    def __init__(self, coord, entry: ConfigEntry) -> None:
        super().__init__(coord)
        self._attr_unique_id = f"{entry.entry_id}_latest"
        self._attr_attribution = "P2000 via Sirene (sireneapp.nl)"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name="Sirene P2000",
                                            manufacturer="Sirene", entry_type=DeviceEntryType.SERVICE,
                                            configuration_url="https://sireneapp.nl/api/")

    @property
    def native_value(self) -> str | None:
        m = (self.coordinator.data or {}).get("latest")
        return (m.get("text") or "")[:255] if m else None

    @property
    def extra_state_attributes(self) -> dict:
        m = (self.coordinator.data or {}).get("latest") or {}
        loc = m.get("location") or {}
        return {
            "id": m.get("id"), "time": m.get("time"), "service": m.get("service_label"), "priority": m.get("priority"),
            "priority_level": m.get("priority_level"), "city": m.get("city"), "street": m.get("street"),
            "region": (m.get("region") or {}).get("name"), "type": (m.get("type") or {}).get("label"),
            "incident_id": m.get("incident_id"), "latitude": loc.get("lat"), "longitude": loc.get("lon"),
            "units": m.get("units"),
        }
