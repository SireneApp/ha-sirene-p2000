"""Event-entiteiten voor automaties zonder YAML.

'Melding': event_type = dienst (brandweer, ambulance, politie, mmt, knrm, overig).
'Incident-update': event_type = soort verloopregel (opschaling, heli, ambulance, brandweer, ingetrokken, omgeving,
overig). In de automatie-editor: trigger 'Entiteit' › Melding › 'Event-type wordt brandweer'.
"""
from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import EVENT_TYPES, UPDATE_TYPES, signal_incident, signal_new
from .entity import SireneEntity, message_attributes


async def async_setup_entry(hass: HomeAssistant, entry, add) -> None:
    add([MessageEvent(entry), UpdateEvent(entry)])


class MessageEvent(SireneEntity, EventEntity):
    _attr_event_types = EVENT_TYPES
    _attr_icon = "mdi:alarm-light-outline"

    def __init__(self, entry) -> None:
        super().__init__(entry, "message")
        self.entry_id = entry.entry_id

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, signal_new(self.entry_id), self._new))

    @callback
    def _new(self, msg: dict) -> None:
        service = str(msg.get("service") or "").lower()
        a = message_attributes(msg)
        self._trigger_event(service if service in EVENT_TYPES else "overig",
                            {"text": msg.get("text"), **{k: v for k, v in a.items() if v is not None and k != "units"}})
        self.async_write_ha_state()


class UpdateEvent(SireneEntity, EventEntity):
    _attr_event_types = UPDATE_TYPES
    _attr_icon = "mdi:timeline-alert-outline"

    def __init__(self, entry) -> None:
        super().__init__(entry, "update")
        self.entry_id = entry.entry_id

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, signal_incident(self.entry_id), self._update))

    @callback
    def _update(self, data: dict | None) -> None:
        if not data:      # alleen de samenvatting veranderde (sensor), geen nieuwe verloopregel
            return
        self._trigger_event(data["category"], {k: v for k, v in data.items()
                                               if v is not None and k not in ("category", "config_entry_id")})
        self.async_write_ha_state()
