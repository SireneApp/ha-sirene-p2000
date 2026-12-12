"""Gedeelde basis: alle entiteiten van een item horen bij één dienst-apparaat met bronvermelding."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN

ATTRIBUTION = "P2000 via Sirene (sireneapp.nl)"


def device_info(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="Sirene",
                      model="P2000 Open API", entry_type=DeviceEntryType.SERVICE,
                      configuration_url="https://sireneapp.nl/api/")


class SireneEntity(Entity):
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, entry: ConfigEntry, key: str) -> None:
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = device_info(entry)


def message_attributes(m: dict | None) -> dict:
    m = m or {}
    loc = m.get("location") or {}
    return {
        "id": m.get("id"), "time": m.get("time"), "service": m.get("service_label"), "priority": m.get("priority"),
        "priority_level": m.get("priority_level"), "city": m.get("city"), "street": m.get("street"),
        "region": (m.get("region") or {}).get("name"), "type": (m.get("type") or {}).get("label"),
        "type_code": (m.get("type") or {}).get("code"), "incident_id": m.get("incident_id"),
        "latitude": loc.get("lat"), "longitude": loc.get("lon"),
        "distance_km": m.get("distance_km"), "direction": m.get("direction"), "units": (m.get("units") or [])[:20],
    }
