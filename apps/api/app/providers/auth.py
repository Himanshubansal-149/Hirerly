"""Auth provider interface: questions we ask the identity provider about a signed-in user."""

from functools import lru_cache
from typing import Protocol

import httpx

from app.core.config import get_settings


class AuthProvider(Protocol):
    async def is_email_confirmed(self, access_token: str) -> bool: ...


class SupabaseAuthProvider:
    """Asks Supabase Auth about the user who owns the given access token."""

    def __init__(self, supabase_url: str, publishable_key: str) -> None:
        self._url = f"{supabase_url}/auth/v1/user"
        self._key = publishable_key

    async def is_email_confirmed(self, access_token: str) -> bool:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(
                self._url, headers={"apikey": self._key, "Authorization": f"Bearer {access_token}"}
            )
        if r.status_code != 200:
            return False
        return bool(r.json().get("email_confirmed_at"))


@lru_cache
def get_auth_provider() -> AuthProvider:
    s = get_settings()
    return SupabaseAuthProvider(s.supabase_url, s.supabase_anon_key)
