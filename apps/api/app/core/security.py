"""Verification of Supabase access tokens (JWTs).

Supabase signs user sessions with an asymmetric key (ES256 or RS256). We fetch the project's
public keys from its JWKS endpoint and verify signature, expiry, issuer and audience locally.
No shared secret is involved.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from jwt import PyJWKClient

from app.core.config import get_settings

ALLOWED_ALGORITHMS = ["ES256", "RS256"]
AUDIENCE = "authenticated"


class InvalidTokenError(Exception):
    pass


@dataclass(frozen=True)
class TokenClaims:
    sub: uuid.UUID
    email: str
    token: str  # the raw access token, needed to ask Supabase about the user


class TokenVerifier:
    def __init__(self, issuer: str, key_for_token: Callable[[str], Any]) -> None:
        self._issuer = issuer
        self._key_for_token = key_for_token

    def verify(self, token: str) -> TokenClaims:
        """Blocking (may fetch JWKS over the network): call from a thread pool."""
        try:
            key = self._key_for_token(token)
            claims = jwt.decode(
                token,
                key,
                algorithms=ALLOWED_ALGORITHMS,
                audience=AUDIENCE,
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub", "aud", "iss"]},
                leeway=30,
            )
        except (jwt.PyJWTError, ValueError) as exc:
            raise InvalidTokenError(type(exc).__name__) from exc

        if claims.get("role") != "authenticated" or claims.get("is_anonymous"):
            raise InvalidTokenError("not a signed-in user")
        email = claims.get("email")
        if not isinstance(email, str) or "@" not in email:
            raise InvalidTokenError("token has no email")
        try:
            sub = uuid.UUID(claims["sub"])
        except ValueError as exc:
            raise InvalidTokenError("bad sub") from exc
        return TokenClaims(sub=sub, email=email.strip().lower(), token=token)


@lru_cache
def get_token_verifier() -> TokenVerifier:
    settings = get_settings()
    if not settings.supabase_url:
        raise RuntimeError("SUPABASE_URL is not set.")
    # PyJWKClient caches keys and refetches when it sees an unknown key id (key rotation).
    jwks = PyJWKClient(settings.supabase_jwks_url, cache_keys=True, lifespan=3600, timeout=10)
    return TokenVerifier(
        issuer=settings.supabase_issuer,
        key_for_token=lambda t: jwks.get_signing_key_from_jwt(t).key,
    )
