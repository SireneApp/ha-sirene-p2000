"""Gedeelde fixtures: custom integrations aan, nep-API-antwoorden."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"
BASE = "https://api.sireneapp.nl/open/v1"
KEY = "sk_" + "a" * 32


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


def msg(mid: int, minutes_ago: float = 0, service: str = "BRANDWEER", incident: int | None = 900, **kw) -> dict:
    t = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")
    return {"id": mid, "time": t, "text": f"P 1 melding {mid}", "service": service,
            "service_label": service.title(), "priority": "P 1", "priority_level": 1, "city": "Utrecht",
            "street": "Damstraat", "region": {"code": 9, "name": "Utrecht"},
            "type": {"code": "brand.woning", "group": "brand", "label": "Woningbrand"}, "incident_id": incident,
            "location": {"lat": 52.0907, "lon": 5.1214}, "units": [], **kw}
