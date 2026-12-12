"""Instellen in twee stappen: sleutel + gebied + diensten + prioriteit, daarna het gebied zelf (kaart, regio's of
woonplaats). Eén sleutel mag meerdere keren: zo volg je bijvoorbeeld Thuis en Werk als aparte items."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SireneAuthError, SireneClient, SireneError
from .const import (AREA_CITY, AREA_NL, AREA_RADIUS, AREA_REGIONS, AREAS, CONF_AREA, CONF_CITY, CONF_KEY,
                    CONF_LAT, CONF_LON, CONF_MAX_LEVEL, CONF_NAME, CONF_RADIUS, CONF_REGIONS, CONF_SERVICES, DOMAIN,
                    LEVELS, REGIONS, SERVICES)

KEY_SELECTOR = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))
REGION_OPTIONS = [selector.SelectOptionDict(value=str(i), label=f"{i} · {name}") for i, name in REGIONS.items()]


def _select(options: list[str], key: str, multiple: bool = False, mode=selector.SelectSelectorMode.LIST):
    return selector.SelectSelector(selector.SelectSelectorConfig(options=options, translation_key=key,
                                                                 multiple=multiple, mode=mode))


def _main_schema(d: dict) -> dict:
    return {
        vol.Required(CONF_AREA, default=d.get(CONF_AREA, AREA_RADIUS)): _select(AREAS, "area"),
        vol.Optional(CONF_SERVICES, default=[str(s).lower() for s in d.get(CONF_SERVICES, [])]): _select(SERVICES, "services", multiple=True),
        vol.Required(CONF_MAX_LEVEL, default=str(d.get(CONF_MAX_LEVEL, "9"))): _select(
            LEVELS, "max_level", mode=selector.SelectSelectorMode.DROPDOWN),
    }


def _area_schema(hass, area: str, d: dict) -> vol.Schema:
    if area == AREA_RADIUS:
        loc = {"latitude": d.get(CONF_LAT) or hass.config.latitude,
               "longitude": d.get(CONF_LON) or hass.config.longitude,
               "radius": float(d.get(CONF_RADIUS) or 5) * 1000}
        return vol.Schema({vol.Required("location", default=loc): selector.LocationSelector(
            selector.LocationSelectorConfig(radius=True, icon="mdi:alarm-light"))})
    if area == AREA_REGIONS:
        return vol.Schema({vol.Required(CONF_REGIONS, default=d.get(CONF_REGIONS, [])): selector.SelectSelector(
            selector.SelectSelectorConfig(options=REGION_OPTIONS, multiple=True,
                                          mode=selector.SelectSelectorMode.DROPDOWN))})
    return vol.Schema({vol.Required(CONF_CITY, default=d.get(CONF_CITY, "")): str})


def _area_values(area: str, user_input: dict) -> dict | None:
    """Alleen het gekozen gebied bewaren; de andere filters leeg. None = ongeldig."""
    out = {CONF_AREA: area, CONF_REGIONS: [], CONF_CITY: "", CONF_RADIUS: 0, CONF_LAT: None, CONF_LON: None}
    if area == AREA_RADIUS:
        loc = user_input["location"]
        km = round(min(max(float(loc.get("radius") or 5000) / 1000, 0.5), 300), 1)
        out.update({CONF_LAT: loc["latitude"], CONF_LON: loc["longitude"], CONF_RADIUS: km})
    elif area == AREA_REGIONS:
        if not user_input.get(CONF_REGIONS):
            return None
        out[CONF_REGIONS] = user_input[CONF_REGIONS]
    elif area == AREA_CITY:
        city = (user_input.get(CONF_CITY) or "").strip()[:60]
        if not city:
            return None
        out[CONF_CITY] = city
    return out


def _title(d: dict) -> str:
    if d.get(CONF_NAME):
        return d[CONF_NAME]
    area = d.get(CONF_AREA)
    if area == AREA_RADIUS:
        return f"P2000 binnen {d[CONF_RADIUS]:g} km"
    if area == AREA_REGIONS:
        names = [REGIONS[int(r)] for r in d[CONF_REGIONS]]
        return "P2000 " + (", ".join(names) if len(names) <= 2 else f"{names[0]} + {len(names) - 1}")
    if area == AREA_CITY:
        return f"P2000 {d[CONF_CITY]}"
    return "P2000 Nederland"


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


class SireneConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    def _known_key(self) -> str:
        for entry in self._async_current_entries(include_ignore=False):
            if entry.data.get(CONF_KEY):
                return entry.data[CONF_KEY]
        return ""

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            key = "".join(user_input[CONF_KEY].split())
            if not (err := await _check_key(self.hass, key)):
                self._data = {**user_input, CONF_KEY: key, CONF_NAME: (user_input.get(CONF_NAME) or "").strip()}
                if user_input[CONF_AREA] == AREA_NL:
                    return self._create(_area_values(AREA_NL, {}))
                return await self.async_step_area()
            errors["base"] = err
        d = user_input or {}
        schema = {vol.Required(CONF_KEY, default=d.get(CONF_KEY, self._known_key())): KEY_SELECTOR,
                  vol.Optional(CONF_NAME, default=d.get(CONF_NAME, "")): str,
                  **_main_schema(d)}
        return self.async_show_form(step_id="user", data_schema=vol.Schema(schema), errors=errors)

    async def async_step_area(self, user_input: dict[str, Any] | None = None):
        area = self._data[CONF_AREA]
        errors: dict[str, str] = {}
        if user_input is not None:
            if (values := _area_values(area, user_input)) is not None:
                return self._create(values)
            errors["base"] = "area_required"
        return self.async_show_form(step_id=f"area_{area}", data_schema=_area_schema(self.hass, area, user_input or {}),
                                    errors=errors)

    async_step_area_radius = async_step_area
    async_step_area_regions = async_step_area
    async_step_area_city = async_step_area

    def _create(self, values: dict):
        data = {**self._data, **values}
        return self.async_create_entry(title=_title(data), data=data)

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
        return self.async_show_form(step_id="reauth_confirm", errors=errors,
                                    data_schema=vol.Schema({vol.Required(CONF_KEY): KEY_SELECTOR}))

    @staticmethod
    @callback
    def async_get_options_flow(entry):
        return SireneOptionsFlow()


class SireneOptionsFlow(config_entries.OptionsFlow):
    """Configureren: zelfde keuzes als bij instellen, zonder sleutel."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    def _current(self) -> dict:
        return {**self.config_entry.data, **self.config_entry.options}

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            self._data = user_input
            if user_input[CONF_AREA] == AREA_NL:
                return self._save(_area_values(AREA_NL, {}))
            return await self.async_step_area()
        return self.async_show_form(step_id="init", data_schema=vol.Schema(_main_schema(self._current())))

    async def async_step_area(self, user_input: dict[str, Any] | None = None):
        area = self._data[CONF_AREA]
        errors: dict[str, str] = {}
        if user_input is not None:
            if (values := _area_values(area, user_input)) is not None:
                return self._save(values)
            errors["base"] = "area_required"
        cur = self._current() if self._current().get(CONF_AREA) == area else {}
        return self.async_show_form(step_id=f"area_{area}", data_schema=_area_schema(self.hass, area, user_input or cur),
                                    errors=errors)

    async_step_area_radius = async_step_area
    async_step_area_regions = async_step_area
    async_step_area_city = async_step_area

    def _save(self, values: dict):
        data = {**self._data, **values}
        if not self.config_entry.data.get(CONF_NAME):
            self.hass.config_entries.async_update_entry(self.config_entry, title=_title(data))
        return self.async_create_entry(title="", data=data)
