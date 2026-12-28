"""Werking: inhalen na herstart, ontdubbelen webhook/poll, 429, handtekening, incident-updates, entiteiten, actie."""
from __future__ import annotations

import time
from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events, async_fire_time_changed

from custom_components.sirene_p2000 import push
from custom_components.sirene_p2000.coordinator import filters_of, hook_filter
from custom_components.sirene_p2000.const import DOMAIN, EVENT, EVENT_UPDATE

from .conftest import BASE, KEY, msg

DATA = {"api_key": KEY, "name": "Thuis", "area": "radius", "radius_km": 3.0, "latitude": 52.09, "longitude": 5.12,
        "regions": [], "city": "", "services": [], "types": [], "capcodes": [], "max_level": "3", "push": False,
        "show_on_map": True, "active_minutes": 30}


def incident(rows, grip=None, withdrawn=False):
    return {"incident": {"id": 900, "title": "Woningbrand", "city": "Utrecht", "street": "Damstraat",
                         "location": {"lat": 52.09, "lon": 5.12}, "message_count": 2},
            "messages": [], "context": {"headline": "Woningbrand", "grip": grip, "units": [{"label": "Tankautospuit"}],
                                        "status": {"ongoing": True, "withdrawn": {"full": True} if withdrawn else None},
                                        "timeline": rows, "news": []}}


async def _setup(hass, aioclient_mock, first, data=DATA, stored=None, hass_storage=None):
    if stored is not None:
        hass_storage[f"{DOMAIN}.e1"] = {"version": 1, "key": f"{DOMAIN}.e1", "data": {"poll_id": stored}}
    aioclient_mock.get(f"{BASE}/messages", json=first)
    aioclient_mock.get(f"{BASE}/incidents/900", json=incident([{"key": "a", "kind": "first", "category": "melding"}]))
    entry = MockConfigEntry(domain=DOMAIN, title="Thuis", data=data, entry_id="e1")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_filters_and_hook_filter(hass: HomeAssistant):
    f = filters_of(hass, {**DATA, "services": ["brandweer", "mmt"], "types": ["brand"], "capcodes": ["1234567"],
                          "max_level": "9", "regions": ["9"]})
    assert ("service", "BRANDWEER") in f and ("service", "MMT") in f and ("type", "brand") in f
    assert ("capcode", "1234567") in f and ("radius_km", 3.0) in f and not any(k == "region" for k, _ in f)
    assert not any(k == "max_level" for k, _ in f)      # 9 = alles: geen filter
    h = hook_filter(f)
    assert h["service"] == ["BRANDWEER", "MMT"] and h["capcode"] == ["1234567"] and h["lat"] == 52.09


async def test_first_start_fires_nothing(hass, aioclient_mock):
    events = async_capture_events(hass, EVENT)
    await _setup(hass, aioclient_mock, {"messages": [msg(10, 60)], "last_id": 10})
    assert events == []
    st = hass.states.get("sensor.thuis_latest_message")
    assert st.state == "P 1 melding 10" and st.attributes["distance_km"] == 0.1


async def test_catch_up_after_restart_only_recent(hass, aioclient_mock, hass_storage):
    events = async_capture_events(hass, EVENT)
    await _setup(hass, aioclient_mock, {"messages": [msg(11, 45), msg(12, 3)], "last_id": 12}, stored=10,
                 hass_storage=hass_storage)
    assert [e.data["id"] for e in events] == [12]                 # 45 min oud: niet meer afvuren
    assert events[0].data["area_name"] == "Thuis" and events[0].data["direction"] in ("noordoost", "oost", "noord", None)
    c = hass.config_entries.async_get_entry("e1").runtime_data
    assert c.received["catch_up"] == 1 and c.poll_id == 12


async def test_push_and_poll_dedupe(hass, aioclient_mock):
    events = async_capture_events(hass, EVENT)
    entry = await _setup(hass, aioclient_mock, {"messages": [msg(10, 60)], "last_id": 10})
    c = entry.runtime_data
    c.async_push(msg(11))
    c.async_push(msg(11))
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE}/messages", json={"messages": [msg(11), msg(12)], "last_id": 12})
    aioclient_mock.get(f"{BASE}/incidents/900", json=incident([]))
    await c.async_refresh()
    assert [e.data["id"] for e in events] == [11, 12]
    assert c.received == {"poll": 1, "push": 1, "catch_up": 0}
    assert hass.states.get("binary_sensor.thuis_dispatch_nearby").state == "on"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_rate_limit_waits(hass, aioclient_mock):
    entry = await _setup(hass, aioclient_mock, {"messages": [], "last_id": 0})
    c = entry.runtime_data
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE}/messages", status=429, headers={"Retry-After": "40"}, json={"detail": "x"})
    aioclient_mock.get(f"{BASE}/incidents/900", json=incident([]))
    await c.async_refresh()
    assert not c.last_update_success and c.rate_limited_until is not None


def test_signature():
    body, secret, ts = b'{"event":"message"}', "whsec_x", str(int(time.time()))
    import hashlib, hmac
    sig = "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    assert push.verify(secret, ts, sig, body)
    assert not push.verify(secret, ts, sig, body + b" ")
    assert not push.verify(secret, str(int(time.time()) - 400), sig, body)
    assert not push.verify("", ts, sig, body)


async def test_incident_updates(hass, aioclient_mock):
    updates = async_capture_events(hass, EVENT_UPDATE)
    entry = await _setup(hass, aioclient_mock, {"messages": [], "last_id": 0})
    c = entry.runtime_data
    c.async_push(msg(20))
    await hass.async_block_till_done()
    assert 900 in c.tracker.tracked and updates == []           # bestaande regels tellen als gezien
    rows = [{"key": "a", "kind": "first", "category": "melding"},
            {"key": "b", "kind": "update", "category": "melding", "title": "Nieuwe pagina"},
            {"key": "c", "kind": "heli_airborne", "category": "heli", "title": "Lifeliner 1 opgestegen"},
            {"key": "d", "kind": "ambu_arrived", "category": "ambulance", "title": "Ambulance ter plaatse"}]
    hass.data[DOMAIN]["incident_cache"].clear()
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE}/incidents/900", json=incident(rows, grip=1))
    aioclient_mock.get(f"{BASE}/messages", json={"messages": [], "last_id": 20})
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()
    assert [(u.data["category"], u.data["title"]) for u in updates] == [
        ("heli", "Lifeliner 1 opgestegen"), ("ambulance", "Ambulance ter plaatse"), ("opschaling", "GRIP 1")]
    st = hass.states.get("sensor.thuis_ongoing_incident")
    assert st.state == "Woningbrand" and st.attributes["grip"] == 1 and st.attributes["heli"] == "Lifeliner 1 opgestegen"
    ev = hass.states.get("event.thuis_incident_update")
    assert ev.attributes["event_type"] == "opschaling"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_get_incident_action_and_diagnostics(hass, aioclient_mock):
    entry = await _setup(hass, aioclient_mock, {"messages": [], "last_id": 0})
    r = await hass.services.async_call(DOMAIN, "get_incident", {"incident_id": 900}, blocking=True, return_response=True)
    assert r["incident"]["id"] == 900
    from custom_components.sirene_p2000.diagnostics import async_get_config_entry_diagnostics
    d = await async_get_config_entry_diagnostics(hass, entry)
    assert d["entry"]["data"]["api_key"] == "**REDACTED**" and KEY not in str(d) and "52.09" not in str(d)


async def test_user_agent_names_the_integration(hass, aioclient_mock):
    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    from custom_components.sirene_p2000.api import SireneClient
    from custom_components.sirene_p2000.const import VERSION
    import json, pathlib
    manifest = json.loads((pathlib.Path(__file__).parents[1] / "custom_components/sirene_p2000/manifest.json").read_text())
    assert manifest["version"] == VERSION
    aioclient_mock.get(f"{BASE}/me", json={"ok": True})
    await SireneClient(async_get_clientsession(hass), "sk_test").me()
    headers = aioclient_mock.mock_calls[-1][3]
    assert headers["User-Agent"].startswith(f"Sirene-HA/{VERSION} HomeAssistant/")


def test_verify_rejects_non_ascii_signature_without_error():
    from custom_components.sirene_p2000.push import verify
    import time
    ts = str(int(time.time()))
    assert verify("whsec_x", ts, "sha256=é" + "0" * 63, b"{}") is False
    assert verify("whsec_x", ts, None, b"{}") is False


def test_diagnostics_redacts_home_and_hook():
    from homeassistant.components.diagnostics import async_redact_data
    from custom_components.sirene_p2000.diagnostics import REDACT
    data = {"api_key": "sk_x", "latitude": 52.1, "hook_filter": {"lat": 52.1, "lon": 5.1}, "city": "Utrecht",
            "capcodes": ["1234567"], "hook_secret": "whsec"}
    out = async_redact_data(data, REDACT)
    flat = repr(out)
    assert "52.1" not in flat and "Utrecht" not in flat and "1234567" not in flat and "whsec" not in flat and "sk_x" not in flat


def test_old_messages_never_fire():
    from custom_components.sirene_p2000.coordinator import _age_minutes
    from custom_components.sirene_p2000.const import CATCH_UP_MINUTES
    assert _age_minutes({"time": "2026-01-01T00:00:00Z"}) > CATCH_UP_MINUTES


async def test_diagnostics_leaves_out_title_and_name(hass, aioclient_mock):
    """De titel bevat de plaats, de capcodes van iemands eigen kazerne of een zelfgekozen naam."""
    from custom_components.sirene_p2000.diagnostics import async_get_config_entry_diagnostics
    entry = await _setup(hass, aioclient_mock, {"messages": [], "last_id": 0}, data={**DATA, "name": "Damstraat 12"})
    hass.config_entries.async_update_entry(entry, title="P2000 capcode 1234567")
    await hass.async_block_till_done()
    d = await async_get_config_entry_diagnostics(hass, entry)
    assert "title" not in d["entry"] and d["entry"]["data"]["name"] == "**REDACTED**"
    assert "1234567" not in str(d) and "Damstraat" not in str(d)


def _map_leftovers(hass):
    """Kaartpunten in het entiteitenregister, ook de verwijderde: die bewaart Home Assistant zolang het item bestaat."""
    from homeassistant.helpers import entity_registry as er
    reg = er.async_get(hass)
    return ([e.entity_id for e in reg.entities.values() if e.domain == "geo_location"],
            [k for k in reg.deleted_entities if k[0] == "geo_location"])


async def test_map_points_never_reach_the_registry(hass, aioclient_mock, monkeypatch):
    from homeassistant.helpers.dispatcher import async_dispatcher_send
    from custom_components.sirene_p2000 import geo_location
    from custom_components.sirene_p2000.const import signal_new
    monkeypatch.setattr(geo_location, "MAX_ON_MAP", 2)
    await _setup(hass, aioclient_mock, {"messages": [], "last_id": 0})
    for mid in (1, 2, 3):   # de derde verdringt de eerste
        async_dispatcher_send(hass, signal_new("e1"), msg(mid))
        await hass.async_block_till_done()
    texts = {s.attributes["text"] for s in hass.states.async_all("geo_location")}
    assert texts == {"P 1 melding 2", "P 1 melding 3"}
    assert _map_leftovers(hass) == ([], [])
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=31))
    await hass.async_block_till_done()
    assert hass.states.async_all("geo_location") == []
    assert _map_leftovers(hass) == ([], [])


@pytest.mark.parametrize("on_map", [True, False])
async def test_old_map_points_are_cleaned_up_at_start(hass, aioclient_mock, on_map):
    """Punten die 1.2.2 en ouder in het register achterlieten verdwijnen, andere entiteiten blijven."""
    from homeassistant.helpers import entity_registry as er
    entry = MockConfigEntry(domain=DOMAIN, title="Thuis", data={**DATA, "show_on_map": on_map}, entry_id="e1")
    entry.add_to_hass(hass)
    reg = er.async_get(hass)
    for mid in (1, 2):
        reg.async_get_or_create("geo_location", DOMAIN, f"e1_msg_{mid}", config_entry=entry)
    other = reg.async_get_or_create("geo_location", "usgs_earthquakes_feed", "e1_msg_9")
    aioclient_mock.get(f"{BASE}/messages", json={"messages": [], "last_id": 0})
    assert await hass.config_entries.async_setup("e1")
    await hass.async_block_till_done()
    assert _map_leftovers(hass)[0] == [other.entity_id]
    assert [e for e in er.async_entries_for_config_entry(reg, "e1") if e.domain == "sensor"]
