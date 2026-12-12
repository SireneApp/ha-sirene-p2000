"""Kleine client voor de Sirene Open API (https://sireneapp.nl/api/)."""
from __future__ import annotations

from typing import Any

import aiohttp

from homeassistant.const import __version__ as HA_VERSION

from .const import BASE_URL, VERSION

# Sirene ziet zo dat het om deze integratie gaat (portaal Gebruik); geen gegevens over de gebruiker
USER_AGENT = f"Sirene-HA/{VERSION} HomeAssistant/{HA_VERSION}"


class SireneError(Exception):
    pass


class SireneAuthError(SireneError):
    pass


class SireneRateLimit(SireneError):
    def __init__(self, retry_after: int) -> None:
        super().__init__(f"te veel verzoeken, opnieuw over {retry_after} s")
        self.retry_after = retry_after


class SireneClient:
    def __init__(self, session: aiohttp.ClientSession, key: str) -> None:
        self._session, self._key = session, key

    async def _req(self, method: str, path: str, params: list[tuple[str, Any]] | None = None,
                   json: dict | None = None) -> Any:
        try:
            async with self._session.request(method, f"{BASE_URL}{path}", params=params or [], json=json,
                                             allow_redirects=False,   # sleutel nooit mee naar een ander adres
                                             headers={"Authorization": f"Bearer {self._key}",
                                                      "User-Agent": USER_AGENT},
                                             timeout=aiohttp.ClientTimeout(total=15)) as r:
                if r.status in (401, 402):
                    raise SireneAuthError(await _detail(r) or "sleutel ongeldig")
                if r.status == 429:
                    try:
                        retry = int(r.headers.get("Retry-After", "60"))
                    except ValueError:
                        retry = 60
                    raise SireneRateLimit(max(1, min(retry, 3600)))
                if r.status >= 400:
                    raise SireneError(await _detail(r) or f"HTTP {r.status}")
                if r.status == 204:
                    return None
                return await r.json()
        except (aiohttp.ClientError, TimeoutError) as e:
            raise SireneError(str(e) or type(e).__name__) from e

    async def me(self) -> dict:
        return await self._req("GET", "/me")

    async def messages(self, filters: list[tuple[str, Any]], since_id: int | None, limit: int = 50) -> dict:
        params = list(filters) + [("limit", limit)]
        if since_id is not None:
            params.append(("since_id", since_id))
        return await self._req("GET", "/messages", params)

    async def incident(self, incident_id: int) -> dict:
        return await self._req("GET", f"/incidents/{int(incident_id)}")

    async def hooks(self) -> list[dict]:
        return (await self._req("GET", "/webhooks"))["webhooks"]

    async def create_hook(self, url: str, flt: dict) -> dict:
        return await self._req("POST", "/webhooks", json={"url": url, "filter": flt})

    async def enable_hook(self, hook_id: int) -> None:
        await self._req("POST", f"/webhooks/{int(hook_id)}/enable")

    async def delete_hook(self, hook_id: int) -> None:
        await self._req("DELETE", f"/webhooks/{int(hook_id)}")


async def _detail(r: aiohttp.ClientResponse) -> str | None:
    try:
        d = await r.json()
    except (aiohttp.ContentTypeError, ValueError):
        return None
    det = d.get("detail") if isinstance(d, dict) else None
    return det if isinstance(det, str) else None
