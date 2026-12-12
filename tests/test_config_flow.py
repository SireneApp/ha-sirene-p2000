"""Instelscherm: gebieden, capcodes, sleutelfouten, meerdere items, reauth en opties."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sirene_p2000.const import DOMAIN

from .conftest import BASE, KEY

ME = {"key": "sk_aaaaaaaa", "per_minute": 60, "used_this_minute": 1, "webhooks": 0, "max_webhooks": 5}
MAIN = {"area": "radius", "services": ["brandweer"], "max_level": "1", "types": [], "capcodes": "",
        "push": False, "show_on_map": True, "active_minutes": 30}


async def _start(hass):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


async def test_radius_flow_creates_entry(hass, aioclient_mock):
    aioclient_mock.get(f"{BASE}/me", json=ME)
    r = await _start(hass)
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "user"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"api_key": f" {KEY} ", "name": "", **MAIN})
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "area_radius"
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"location": {"latitude": 52.09, "longitude": 5.12, "radius": 2700}})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["title"] == "P2000 binnen 2.7 km"
    d = r["data"]
    assert d["api_key"] == KEY and d["radius_km"] == 2.7 and d["latitude"] == 52.09 and d["capcodes"] == []
    assert d["regions"] == [] and d["city"] == ""


async def test_nl_with_capcodes_and_second_entry_same_key(hass, aioclient_mock):
    aioclient_mock.get(f"{BASE}/me", json=ME)
    MockConfigEntry(domain=DOMAIN, title="Thuis", data={"api_key": KEY}).add_to_hass(hass)
    r = await _start(hass)
    key_field = next(f for f in r["data_schema"].schema if str(f) == "api_key")
    assert key_field.default is vol.UNDEFINED   # de bestaande sleutel gaat niet naar de browser
    r = await hass.config_entries.flow.async_configure(   # leeg = de sleutel van het eerste item
        r["flow_id"], {"name": "", **MAIN, "area": "nl", "capcodes": "1234567, 0123456"})
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["title"] == "P2000 capcode 1234567, 0123456"
    assert r["data"]["capcodes"] == ["1234567", "0123456"] and r["data"]["api_key"] == KEY


async def test_bad_capcode_and_bad_key(hass, aioclient_mock):
    aioclient_mock.get(f"{BASE}/me", status=401, json={"detail": "Onbekende sleutel"})
    r = await _start(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"api_key": KEY, **MAIN, "capcodes": "12ab"})
    assert r["errors"] == {"capcodes": "invalid_capcode"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"api_key": KEY, **MAIN})
    assert r["errors"] == {"base": "invalid_auth"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"api_key": "geen-sleutel", **MAIN})
    assert r["errors"] == {"base": "invalid_format"}


async def test_regions_need_a_choice(hass, aioclient_mock):
    aioclient_mock.get(f"{BASE}/me", json=ME)
    r = await _start(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"api_key": KEY, **MAIN, "area": "regions"})
    assert r["step_id"] == "area_regions"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"regions": []})
    assert r["errors"] == {"base": "area_required"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"regions": ["9", "14"]})
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["title"] == "P2000 Utrecht, Gooi en Vechtstreek"


async def test_reauth_keeps_filters(hass, aioclient_mock):
    aioclient_mock.get(f"{BASE}/me", json=ME)
    entry = MockConfigEntry(domain=DOMAIN, title="Thuis", data={"api_key": "sk_" + "b" * 32, **MAIN, "area": "nl"})
    entry.add_to_hass(hass)
    r = await entry.start_reauth_flow(hass)
    assert r["step_id"] == "reauth_confirm"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"api_key": KEY})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "reauth_successful"
    assert entry.data["api_key"] == KEY and entry.data["services"] == ["brandweer"]
