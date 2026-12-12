"""Sirene P2000 voor Home Assistant: constanten."""
DOMAIN = "sirene_p2000"
BASE_URL = "https://api.sireneapp.nl/open/v1"
EVENT = "sirene_p2000_melding"
SCAN_SECONDS = 15

CONF_KEY = "api_key"
CONF_REGIONS = "regions"
CONF_SERVICES = "services"
CONF_MAX_LEVEL = "max_level"
CONF_CITY = "city"
CONF_RADIUS = "radius_km"
CONF_LAT = "latitude"
CONF_LON = "longitude"
CONF_AREA = "area"
CONF_NAME = "name"

AREA_NL, AREA_RADIUS, AREA_REGIONS, AREA_CITY = "nl", "radius", "regions", "city"
AREAS = [AREA_RADIUS, AREA_REGIONS, AREA_CITY, AREA_NL]
LEVELS = ["1", "2", "3", "9"]   # priority_level van de API: 1 spoed, 2 gepaste spoed, 3 geen spoed, 9 alles

SERVICES = ["brandweer", "ambulance", "politie", "mmt", "knrm"]   # API verwacht hoofdletters (filters_of)

REGIONS = {
    1: "Groningen", 2: "Fryslân", 3: "Drenthe", 4: "IJsselland", 5: "Twente", 6: "Noord- en Oost-Gelderland",
    7: "Gelderland-Midden", 8: "Gelderland-Zuid", 9: "Utrecht", 10: "Noord-Holland-Noord", 11: "Zaanstreek-Waterland",
    12: "Kennemerland", 13: "Amsterdam-Amstelland", 14: "Gooi en Vechtstreek", 15: "Haaglanden", 16: "Hollands-Midden",
    17: "Rotterdam-Rijnmond", 18: "Zuid-Holland-Zuid", 19: "Zeeland", 20: "Midden- en West-Brabant",
    21: "Brabant-Noord", 22: "Brabant-Zuidoost", 23: "Limburg-Noord", 24: "Zuid-Limburg", 25: "Flevoland",
}
