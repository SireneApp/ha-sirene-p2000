"""Sirene P2000 voor Home Assistant: constanten."""
DOMAIN = "sirene_p2000"
VERSION = "1.2.1"   # gelijk aan manifest.json; gaat mee in de User-Agent
BASE_URL = "https://api.sireneapp.nl/open/v1"
EVENT = "sirene_p2000_melding"
SCAN_SECONDS = 15            # pollen zonder webhook
SAFETY_SECONDS = 120         # pollen als vangnet naast de webhook
CATCH_UP_MINUTES = 10        # na een herstart: gemiste meldingen jonger dan dit alsnog als event
MAX_ON_MAP = 50
STORAGE_VERSION = 1

CONF_KEY = "api_key"
CONF_NAME = "name"
CONF_AREA = "area"
CONF_REGIONS = "regions"
CONF_CITY = "city"
CONF_RADIUS = "radius_km"
CONF_LAT = "latitude"
CONF_LON = "longitude"
CONF_SERVICES = "services"
CONF_TYPES = "types"
CONF_CAPCODES = "capcodes"
CONF_MAX_LEVEL = "max_level"
CONF_PUSH = "push"
CONF_ACTIVE_MIN = "active_minutes"
CONF_MAP = "show_on_map"
# door de integratie zelf beheerd (webhook)
CONF_WEBHOOK_ID = "webhook_id"
CONF_HOOK_ID = "hook_id"
CONF_HOOK_SECRET = "hook_secret"
CONF_HOOK_URL = "hook_url"
CONF_HOOK_FILTER = "hook_filter"

AREA_NL, AREA_RADIUS, AREA_REGIONS, AREA_CITY = "nl", "radius", "regions", "city"
AREAS = [AREA_RADIUS, AREA_REGIONS, AREA_CITY, AREA_NL]
LEVELS = ["1", "2", "3", "9"]   # priority_level van de API: 1 spoed, 2 gepaste spoed, 3 geen spoed, 9 alles
DEFAULT_LEVEL = "3"
DEFAULT_ACTIVE_MIN = 30

SERVICES = ["brandweer", "ambulance", "politie", "mmt", "knrm"]   # API verwacht hoofdletters (filters_of)
TYPE_GROUPS = ["brand", "medisch", "ongeval", "verkeer", "gas", "hulp", "water", "dier", "alarm", "assist",
               "geweld", "orde", "info"]
EVENT_TYPES = [*SERVICES, "overig"]

REGIONS = {
    1: "Groningen", 2: "Fryslân", 3: "Drenthe", 4: "IJsselland", 5: "Twente", 6: "Noord- en Oost-Gelderland",
    7: "Gelderland-Midden", 8: "Gelderland-Zuid", 9: "Utrecht", 10: "Noord-Holland-Noord", 11: "Zaanstreek-Waterland",
    12: "Kennemerland", 13: "Amsterdam-Amstelland", 14: "Gooi en Vechtstreek", 15: "Haaglanden", 16: "Hollands-Midden",
    17: "Rotterdam-Rijnmond", 18: "Zuid-Holland-Zuid", 19: "Zeeland", 20: "Midden- en West-Brabant",
    21: "Brabant-Noord", 22: "Brabant-Zuidoost", 23: "Limburg-Noord", 24: "Zuid-Limburg", 25: "Flevoland",
}


def signal_new(entry_id: str) -> str:
    """Dispatcher-signaal per item: er is een nieuwe melding (voor event-, binaire- en kaartentiteiten)."""
    return f"{DOMAIN}_{entry_id}_new"

EVENT_UPDATE = "sirene_p2000_update"
INCIDENT_HOURS = 4           # een incident volgen tot 4 uur na de laatste nieuwe informatie
INCIDENT_POLL_SECONDS = 60
MAX_TRACKED = 5
UPDATE_TYPES = ["opschaling", "heli", "ambulance", "brandweer", "ingetrokken", "omgeving", "overig"]


def signal_incident(entry_id: str) -> str:
    """Dispatcher-signaal per item: een gevolgd incident is bijgewerkt (sensor) of heeft een nieuwe verloopregel."""
    return f"{DOMAIN}_{entry_id}_incident"
