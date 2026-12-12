"""Afstand en richting vanaf het midden van het gebied (of de thuislocatie)."""
from __future__ import annotations

import math

_DIRS = ["noord", "noordoost", "oost", "zuidoost", "zuid", "zuidwest", "west", "noordwest"]


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def direction(deg: float) -> str:
    return _DIRS[int((deg + 22.5) // 45) % 8]


def where(origin: tuple[float, float], msg: dict) -> dict:
    """{'distance_km': 2.4, 'direction': 'noordoost'} of leeg als de melding geen plek heeft."""
    loc = msg.get("location") or {}
    lat, lon = loc.get("lat"), loc.get("lon")
    if lat is None or lon is None:
        return {}
    d = distance_km(origin[0], origin[1], lat, lon)
    return {"distance_km": round(d, 1), "direction": direction(bearing(origin[0], origin[1], lat, lon)) if d >= 0.05 else None}
