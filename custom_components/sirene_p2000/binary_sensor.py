"""Binaire sensor 'Inzet in de buurt': aan vanaf een nieuwe melding tot X minuten later (instelbaar)."""
from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import CONF_ACTIVE_MIN, DEFAULT_ACTIVE_MIN, signal_new
from .entity import SireneEntity, message_attributes


async def async_setup_entry(hass: HomeAssistant, entry, add) -> None:
    add([ActiveSensor(entry)])


class ActiveSensor(SireneEntity, BinarySensorEntity, RestoreEntity):
    _attr_device_class = BinarySensorDeviceClass.SAFETY
    _attr_should_poll = False

    def __init__(self, entry) -> None:
        super().__init__(entry, "active")
        self.entry = entry
        self.minutes = int({**entry.data, **entry.options}.get(CONF_ACTIVE_MIN) or DEFAULT_ACTIVE_MIN)
        self.until: datetime | None = None
        self.last: dict | None = None
        self._cancel = None

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, signal_new(self.entry.entry_id), self._new))
        if (old := await self.async_get_last_state()) and (u := old.attributes.get("until")):
            until = dt_util.parse_datetime(u)
            if until and until > dt_util.utcnow():
                self._arm(until)
        self.async_on_remove(lambda: self._cancel and self._cancel())

    @callback
    def _new(self, msg: dict) -> None:
        self.last = msg
        self._arm(dt_util.utcnow() + timedelta(minutes=self.minutes))

    @callback
    def _arm(self, until: datetime) -> None:
        if self._cancel:
            self._cancel()
        self.until = until
        self._cancel = async_track_point_in_utc_time(self.hass, self._off, until)
        self.async_write_ha_state()

    @callback
    def _off(self, _now) -> None:
        self.until, self._cancel = None, None
        self.async_write_ha_state()

    @property
    def is_on(self) -> bool:
        return self.until is not None

    @property
    def extra_state_attributes(self) -> dict:
        a = message_attributes(self.last) if self.last else {}
        return {"until": self.until.isoformat() if self.until else None, "minutes": self.minutes,
                "text": (self.last or {}).get("text"),
                **{k: a.get(k) for k in ("service", "priority", "city", "street", "distance_km", "incident_id")
                   if a.get(k) is not None}}
