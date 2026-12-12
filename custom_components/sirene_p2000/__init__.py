"""Sirene P2000: P2000-meldingen en het verloop van incidenten in Home Assistant, via de Sirene Open API.

Meldingen komen binnen via een Sirene-webhook (direct, als Home Assistant een publiek https-adres heeft) of door
te pollen. Elke nieuwe melding: event `sirene_p2000_melding`, event-entiteit 'Melding', sensor 'Laatste melding',
binaire sensor 'Inzet in de buurt' en (optioneel) een punt op de kaart. Het incident van de melding wordt gevolgd:
nieuwe verloopregels (opschaling, heli, vertrek/aankomst, ingetrokken) worden event `sirene_p2000_update`.
"""
from __future__ import annotations

import logging

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from . import push
from .api import SireneClient, SireneError
from .const import CONF_KEY, CONF_PUSH, DOMAIN
from .coordinator import SireneCoordinator
from .incidents import IncidentTracker

log = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.EVENT, Platform.GEO_LOCATION]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
SERVICE_GET_INCIDENT = "get_incident"

type SireneConfigEntry = ConfigEntry[SireneCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async def get_incident(call: ServiceCall) -> ServiceResponse:
        entries = [e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]
        if want := call.data.get("config_entry_id"):
            entries = [e for e in entries if e.entry_id == want]
        if not entries:
            raise ServiceValidationError("Geen geladen Sirene P2000-item gevonden",
                                         translation_domain=DOMAIN, translation_key="no_entry")
        try:
            return await entries[0].runtime_data.client.incident(call.data["incident_id"])
        except SireneError as e:
            raise HomeAssistantError(f"Incident niet opgehaald: {e}") from e

    hass.services.async_register(
        DOMAIN, SERVICE_GET_INCIDENT, get_incident,
        schema=vol.Schema({vol.Required("incident_id"): vol.Coerce(int), vol.Optional("config_entry_id"): cv.string}),
        supports_response=SupportsResponse.ONLY)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SireneConfigEntry) -> bool:
    coord = SireneCoordinator(hass, entry)
    coord.tracker = IncidentTracker(hass, coord)
    await coord.async_config_entry_first_refresh()
    entry.runtime_data = coord
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coord.tracker.start()
    entry.async_on_unload(coord.tracker.stop)
    coord.options_snapshot = (dict(entry.options), entry.title)
    entry.async_on_unload(entry.add_update_listener(_updated))
    if {**entry.data, **entry.options}.get(CONF_PUSH, True):
        entry.async_create_background_task(hass, push.async_enable(hass, entry, coord), f"{DOMAIN} webhook")
    else:
        entry.async_create_background_task(hass, push.async_disable(hass, entry, coord.client), f"{DOMAIN} webhook uit")
    return True


async def _updated(hass: HomeAssistant, entry: SireneConfigEntry) -> None:
    """Alleen herladen als de gebruiker iets veranderde (opties of naam), niet als wij webhookgegevens opslaan."""
    if entry.runtime_data.options_snapshot != (dict(entry.options), entry.title):
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SireneConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    client = SireneClient(async_get_clientsession(hass), entry.data[CONF_KEY])
    await push.async_remove(hass, entry, client)
