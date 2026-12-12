"""Direct ontvangen via een Sirene-webhook.

Home Assistant krijgt een eigen webhook-adres (Nabu Casa-cloudhook of de externe https-URL). De integratie maakt bij
Sirene een webhook met dezelfde filters die naar dat adres wijst, en bewaart id en geheim in het item. Elke
aflevering wordt gecontroleerd: X-Sirene-Signature = sha256=HMAC(geheim, "<X-Sirene-Timestamp>.<body>"), tijdstempel
hoogstens 5 minuten oud. Zonder publiek https-adres valt het item terug op pollen (elke 15 s).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from urllib.parse import urlsplit

from aiohttp import web
from homeassistant.components import webhook
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.network import NoURLAvailableError

from .api import SireneError
from .const import CONF_HOOK_FILTER, CONF_HOOK_ID, CONF_HOOK_SECRET, CONF_HOOK_URL, CONF_WEBHOOK_ID, DOMAIN
from .coordinator import SireneCoordinator, hook_filter

log = logging.getLogger(__name__)
MAX_SKEW_S = 300
MAX_BODY = 256 * 1024      # een melding is een paar kB
_last_warn = [0.0]


def _warn(msg: str) -> None:
    """Hooguit één waarschuwing per minuut: een vreemde POST mag het logboek niet volspammen."""
    if time.monotonic() - _last_warn[0] > 60:
        _last_warn[0] = time.monotonic()
        log.warning(msg)


def verify(secret: str, ts: str | None, sig: str | None, body: bytes, now: float | None = None) -> bool:
    if not ts or not sig or not secret:
        return False
    try:
        if abs((now or time.time()) - int(ts)) > MAX_SKEW_S:
            return False
    except ValueError:
        return False
    want = "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(want.encode(), sig.encode("utf-8", "replace"))   # bytes: ook niet-ASCII geeft False


async def _public_url(hass: HomeAssistant, webhook_id: str) -> str | None:
    if "cloud" in hass.config.components:
        from homeassistant.components import cloud
        if cloud.async_active_subscription(hass):
            try:
                return await cloud.async_get_or_create_cloudhook(hass, webhook_id)
            except Exception as e:   # cloud niet ingelogd of tijdelijk weg: externe URL proberen
                log.debug("cloudhook niet gelukt: %s", e)
    try:
        url = webhook.async_generate_url(hass, webhook_id, allow_internal=False, allow_ip=False, prefer_external=True)
    except NoURLAvailableError:
        return None
    u = urlsplit(url)
    return url if u.scheme == "https" and (u.port or 443) in (443, 8443) else None


async def async_enable(hass: HomeAssistant, entry: ConfigEntry, coord: SireneCoordinator) -> None:
    """Webhook-ontvangst opzetten; bij elk probleem gewoon pollen (coord.set_push(False, reden))."""
    data = dict(entry.data)
    webhook_id = data.get(CONF_WEBHOOK_ID) or webhook.async_generate_id()

    async def handle(hass: HomeAssistant, wid: str, request: web.Request) -> web.Response:
        ts, sig = request.headers.get("X-Sirene-Timestamp"), request.headers.get("X-Sirene-Signature")
        secret = entry.data.get(CONF_HOOK_SECRET) or ""
        if not ts or not sig or not secret or (request.content_length or 0) > MAX_BODY:
            _warn("Sirene-webhook zonder geldige koppen genegeerd")
            return web.Response(status=401)
        body = b""
        while len(body) <= MAX_BODY:   # read(n) geeft per keer hooguit één stuk: doorlezen tot het einde of de grens
            chunk = await request.content.read(65536)
            if not chunk:
                break
            body += chunk
        if len(body) > MAX_BODY or not verify(secret, ts, sig, body):
            _warn("Sirene-webhook met ongeldige handtekening genegeerd")
            return web.Response(status=401)
        try:
            payload = json.loads(body)
        except ValueError:
            return web.Response(status=400)
        if isinstance(payload, dict) and isinstance(payload.get("message"), dict):
            coord.async_push(payload["message"])
        return web.Response(status=200)

    webhook.async_register(hass, DOMAIN, f"Sirene P2000 · {entry.title}", webhook_id, handle,
                           allowed_methods=["POST"], local_only=False)
    entry.async_on_unload(lambda: webhook.async_unregister(hass, webhook_id))

    url = await _public_url(hass, webhook_id)
    if not url:
        coord.set_push(False, "geen publiek https-adres (Nabu Casa of externe URL)")
        _save(hass, entry, {CONF_WEBHOOK_ID: webhook_id})
        return
    flt = hook_filter(coord.filters)
    try:
        hook_id = data.get(CONF_HOOK_ID)
        hooks = {h["id"]: h for h in await coord.client.hooks()}
        current = hooks.get(hook_id) if hook_id else None
        if current and (current["url"] != url or data.get(CONF_HOOK_FILTER) != flt or not data.get(CONF_HOOK_SECRET)):
            await coord.client.delete_hook(current["id"])
            current = None
        if current and not current.get("active"):
            await coord.client.enable_hook(current["id"])
        if not current:
            made = await coord.client.create_hook(url, flt)
            data.update({CONF_HOOK_ID: made["id"], CONF_HOOK_SECRET: made["secret"]})
        _save(hass, entry, {CONF_WEBHOOK_ID: webhook_id, CONF_HOOK_ID: data[CONF_HOOK_ID],
                            CONF_HOOK_SECRET: data[CONF_HOOK_SECRET], CONF_HOOK_URL: url, CONF_HOOK_FILTER: flt})
    except SireneError as e:
        log.info("Sirene-webhook niet ingesteld (%s); %s pollt elke 15 s", e, entry.title)
        coord.set_push(False, str(e))
        _save(hass, entry, {CONF_WEBHOOK_ID: webhook_id})
        return
    coord.set_push(True)


def _save(hass: HomeAssistant, entry: ConfigEntry, values: dict) -> None:
    if any(entry.data.get(k) != v for k, v in values.items()):
        hass.config_entries.async_update_entry(entry, data={**entry.data, **values})


async def async_disable(hass: HomeAssistant, entry: ConfigEntry, client) -> None:
    """Direct ontvangen uitgezet: de webhook bij Sirene weghalen (anders blijft Sirene naar een dicht adres posten)."""
    if not (hook_id := entry.data.get(CONF_HOOK_ID)):
        return
    try:
        await client.delete_hook(hook_id)
    except SireneError as e:
        log.debug("webhook %s niet verwijderd: %s", hook_id, e)
        return
    data = {k: v for k, v in entry.data.items() if k not in (CONF_HOOK_ID, CONF_HOOK_SECRET, CONF_HOOK_URL, CONF_HOOK_FILTER)}
    hass.config_entries.async_update_entry(entry, data=data)


async def async_remove(hass: HomeAssistant, entry: ConfigEntry, client) -> None:
    """Item verwijderd: Sirene-webhook en cloudhook opruimen (fouten negeren: de webhook valt dan vanzelf uit)."""
    if hook_id := entry.data.get(CONF_HOOK_ID):
        try:
            await client.delete_hook(hook_id)
        except SireneError as e:
            log.debug("webhook %s niet verwijderd: %s", hook_id, e)
    if (wid := entry.data.get(CONF_WEBHOOK_ID)) and "cloud" in hass.config.components:
        from homeassistant.components import cloud
        try:
            await cloud.async_delete_cloudhook(hass, wid)
        except Exception:   # er was geen cloudhook
            pass
