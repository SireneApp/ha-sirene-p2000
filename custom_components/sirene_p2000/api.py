"""Kleine client voor de Sirene Open API (https://sireneapp.nl/api/)."""
from __future__ import annotations

from typing import Any

import aiohttp

from .const import BASE_URL


class SireneError(Exception):
    pass


class SireneAuthError(SireneError):
    pass


class SireneClient:
    def __init__(self, session: aiohttp.ClientSession, key: str) -> None:
        self._session, self._key = session, key

    async def _get(self, path: str, params: list[tuple[str, Any]] | None = None) -> dict:
        try:
            async with self._session.get(f"{BASE_URL}{path}", params=params or [],
                                         headers={"Authorization": f"Bearer {self._key}"},
                                         timeout=aiohttp.ClientTimeout(total=15)) as r:
                if r.status in (401, 402):
                    try:
                        detail = (await r.json()).get("detail")
                    except (aiohttp.ContentTypeError, ValueError):
                        detail = None
                    raise SireneAuthError(detail or "sleutel ongeldig")
                if r.status == 429:
                    raise SireneError(f"te veel verzoeken, opnieuw over {r.headers.get('Retry-After', '?')} s")
                r.raise_for_status()
                return await r.json()
        except (aiohttp.ClientError, TimeoutError) as e:
            raise SireneError(str(e) or type(e).__name__) from e

    async def me(self) -> dict:
        return await self._get("/me")

    async def messages(self, filters: list[tuple[str, Any]], since_id: int | None, limit: int = 50) -> dict:
        params = list(filters) + [("limit", limit)]
        if since_id is not None:
            params.append(("since_id", since_id))
        return await self._get("/messages", params)
