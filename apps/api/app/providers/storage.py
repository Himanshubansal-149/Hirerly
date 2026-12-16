"""File storage interface plus the Supabase Storage implementation (REST API, server key)."""

from functools import lru_cache
from typing import Protocol
from urllib.parse import quote

import httpx

from app.core.config import get_settings


class StorageError(Exception):
    pass


class StorageClient(Protocol):
    async def upload(self, bucket: str, path: str, data: bytes, content_type: str) -> None: ...

    async def delete(self, bucket: str, path: str) -> None: ...

    async def signed_url(self, bucket: str, path: str, expires_in: int) -> str: ...


class SupabaseStorage:
    def __init__(self, supabase_url: str, secret_key: str) -> None:
        self._base = f"{supabase_url}/storage/v1"
        self._headers = {"apikey": secret_key}
        # Legacy service_role keys are JWTs and must also be sent as a bearer token.
        if secret_key.startswith("eyJ"):
            self._headers["Authorization"] = f"Bearer {secret_key}"

    async def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        headers = {**self._headers, **kwargs.pop("headers", {})}
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.request(method, url, headers=headers, **kwargs)
        if r.status_code >= 400:
            # Never include file contents; the response body is Supabase's error JSON.
            raise StorageError(f"storage {method} failed with HTTP {r.status_code}: {r.text[:200]}")
        return r

    async def upload(self, bucket: str, path: str, data: bytes, content_type: str) -> None:
        await self._request(
            "POST",
            f"{self._base}/object/{bucket}/{quote(path)}",
            content=data,
            headers={"Content-Type": content_type, "x-upsert": "false"},
        )

    async def delete(self, bucket: str, path: str) -> None:
        await self._request("DELETE", f"{self._base}/object/{bucket}", json={"prefixes": [path]})

    async def signed_url(self, bucket: str, path: str, expires_in: int) -> str:
        r = await self._request(
            "POST",
            f"{self._base}/object/sign/{bucket}/{quote(path)}",
            json={"expiresIn": expires_in},
        )
        signed = r.json().get("signedURL") or r.json().get("signedUrl")
        if not signed:
            raise StorageError("storage did not return a signed URL")
        return f"{self._base}{signed}"


@lru_cache
def get_storage() -> StorageClient:
    s = get_settings()
    return SupabaseStorage(s.supabase_url, s.supabase_service_role_key)
