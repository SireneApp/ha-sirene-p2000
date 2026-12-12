"""Instellen: API-sleutel (Sirene Pro) + filters. Filters later te wijzigen via Opties."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SireneAuthError, SireneClient, SireneError
from .const import (CONF_CITY, CONF_KEY, CONF_MAX_LEVEL, CONF_RADIUS, CONF_REGIONS, CONF_SERVICES, DOMAIN,
                    REGIONS, SERVICES)

REGION_OPTIONS = [selector.SelectOptionDict(value=str(i), label=f"{i} · {name}") for i, name in REGIONS.items()]
KEY_SCHEMA = vol.Schema({vol.Required(CONF_KEY): selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))})


async def _check_key(hass, key: str) -> str | None:
    """None als de sleutel werkt, anders de foutcode voor het formulier."""
    if not key.startswith("sk_"):
        return "invalid_format"
    try:
        await SireneClient(async_get_clientsession(hass), key).me()
    except SireneAuthError:
        return "invalid_auth"
    except SireneError:
        return "cannot_connect"
    return None


def _filter_schema(d: dict) -> dict:
    return {
        vol.Optional(CONF_REGIONS, default=d.get(CONF_REGIONS, [])): selector.SelectSelector(
            selector.SelectSelectorConfig(options=REGION_OPTIONS, multiple=True, mode=selector.SelectSelectorMode.DROPDOWN)),
        vol.Optional(CONF_SERVICES, default=d.get(CONF_SERVICES, [])): selector.SelectSelector(
            selector.SelectSelectorConfig(options=SERVICES, multiple=True)),
        vol.Optional(CONF_MAX_LEVEL, default=d.get(CONF_MAX_LEVEL, 9)): vol.All(vol.Coerce(int), vol.Range(min=1, max=9)),
        vol.Optional(CONF_CITY, default=d.get(CONF_CITY, "")): str,
        vol.Optional(CONF_RADIUS, default=d.get(CONF_RADIUS, 0)): vol.All(vol.Coerce(float), vol.Range(min=0, max=300)),
    }


class SireneConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            key = "".join(user_input[CONF_KEY].split())
            if not (err := await _check_key(self.hass, key)):
                await self.async_set_unique_id(key[:11])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Sirene P2000", data={**user_input, CONF_KEY: key})
            errors["base"] = err
        return self.async_show_form(step_id="user", errors=errors,
                                    data_schema=KEY_SCHEMA.extend(_filter_schema(user_input or {})))

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None):
        """Sleutel ingetrokken of Pro verlopen: nieuwe sleutel plakken, filters blijven."""
        errors: dict[str, str] = {}
        if user_input is not None:
            key = "".join(user_input[CONF_KEY].split())
            if not (err := await _check_key(self.hass, key)):
                return self.async_update_reload_and_abort(self._get_reauth_entry(), data_updates={CONF_KEY: key})
            errors["base"] = err
        return self.async_show_form(step_id="reauth_confirm", data_schema=KEY_SCHEMA, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(entry):
        return SireneOptionsFlow(entry)


class SireneOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, entry) -> None:
        self._entry = entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        cur = {**self._entry.data, **self._entry.options}
        return self.async_show_form(step_id="init", data_schema=vol.Schema(_filter_schema(cur)))
