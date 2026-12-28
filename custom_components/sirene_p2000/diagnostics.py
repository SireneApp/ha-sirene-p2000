"""Diagnose-download (Instellingen › Apparaten › Sirene P2000 › Diagnose downloaden), sleutel en geheimen weg."""
from __future__ import annotations

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import (CONF_CAPCODES, CONF_CITY, CONF_HOOK_FILTER, CONF_HOOK_SECRET, CONF_HOOK_URL, CONF_KEY, CONF_LAT,
                    CONF_LON, CONF_NAME, CONF_WEBHOOK_ID)

# alles wat naar iemands huis of kazerne wijst gaat eruit: diagnoses belanden in openbare GitHub-issues.
# Ook de titel van het item ontbreekt daarom bewust: die bevat de plaats, de capcodes of een eigen naam.
REDACT = {CONF_KEY, CONF_HOOK_SECRET, CONF_HOOK_URL, CONF_WEBHOOK_ID, CONF_LAT, CONF_LON, CONF_HOOK_FILTER, CONF_CITY,
          CONF_CAPCODES, CONF_NAME, "latitude", "longitude", "lat", "lon", "city", "capcode"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry) -> dict:
    c = entry.runtime_data
    return {
        "entry": {"data": async_redact_data(dict(entry.data), REDACT),
                  "options": async_redact_data(dict(entry.options), REDACT)},
        "filters": [(k, "**REDACTED**" if k in ("lat", "lon", "city", "capcode") else v) for k, v in c.filters],
        "poll": {"interval_s": c.update_interval.total_seconds() if c.update_interval else None,
                 "cursor": c.poll_id, "last_success": c.last_update_success,
                 "rate_limited_until": c.rate_limited_until.isoformat() if c.rate_limited_until else None},
        "push": {"active": c.push_active, "error": c.push_error},
        "received": c.received,
        "latest_message_id": (c.latest or {}).get("id"),
        "incidents": {"tracked": sorted(c.tracker.tracked) if c.tracker else [],
                      "updates": c.tracker.updates if c.tracker else 0},
    }
