"""Token verification, user provisioning, admin bootstrap and suspension."""

import psycopg
from cryptography.hazmat.primitives.asymmetric import ec

from tests.conftest import ADMIN_EMAIL, _plain, auth, make_token, user_id_for


async def _me(client, headers):
    return await client.get("/api/v1/me", headers=headers)


async def test_missing_token_is_401_with_error_shape(client, db):
    r = await client.get("/api/v1/me")
    assert r.status_code == 401
    assert r.json() == {"error": {"code": "not_authenticated", "message": "Please sign in."}}


async def test_garbage_token_is_401(client, db):
    r = await _me(client, {"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_token"


async def test_expired_token_is_401(client, db):
    r = await _me(client, auth("a@x.com", expires_in=-120))
    assert r.status_code == 401


async def test_wrong_issuer_is_401(client, db):
    r = await _me(client, auth("a@x.com", issuer="https://evil.supabase.co/auth/v1"))
    assert r.status_code == 401


async def test_wrong_audience_is_401(client, db):
    r = await _me(client, auth("a@x.com", audience="something-else"))
    assert r.status_code == 401


async def test_token_signed_by_another_key_is_401(client, db):
    r = await _me(client, auth("a@x.com", key=ec.generate_private_key(ec.SECP256R1())))
    assert r.status_code == 401


async def test_hs256_token_is_rejected(client, db):
    # An attacker cannot downgrade to a shared-secret algorithm.
    token = make_token("a@x.com", key="x" * 32, algorithm="HS256")
    r = await _me(client, {"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


async def test_anonymous_and_service_tokens_are_rejected(client, db):
    assert (await _me(client, auth("a@x.com", is_anonymous=True))).status_code == 401
    assert (await _me(client, auth("a@x.com", role="service_role"))).status_code == 401


async def test_first_request_provisions_user_without_role(client, db):
    r = await _me(client, auth("New.User@Example.com"))
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == str(user_id_for("New.User@Example.com"))
    assert body["email"] == "new.user@example.com"
    assert body["role"] is None
    assert body["email_verified"] is True
    assert body["consents_accepted"] == {"terms": False, "privacy": False, "ai_interview": False}
    assert body["company"] is None


async def test_admin_email_becomes_admin(client, db):
    r = await _me(client, auth(ADMIN_EMAIL.upper()))
    assert r.json()["role"] == "admin"


async def test_unconfirmed_admin_email_does_not_become_admin(client, db, fake_auth):
    fake_auth.unconfirmed.add(ADMIN_EMAIL)
    r = await _me(client, auth(ADMIN_EMAIL))
    assert r.json()["role"] is None
    assert r.json()["email_verified"] is False

    # Once the email is confirmed, the next request promotes the account.
    fake_auth.unconfirmed.clear()
    r = await _me(client, auth(ADMIN_EMAIL))
    assert r.json()["role"] == "admin"


async def test_suspended_user_is_403(client, db):
    await _me(client, auth("bad@x.com"))
    with psycopg.connect(_plain(db), autocommit=True) as conn:
        conn.execute("UPDATE users SET status = 'suspended' WHERE email = 'bad@x.com'")
    r = await _me(client, auth("bad@x.com"))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "account_suspended"


async def test_consent_version_mismatch_is_409(client, db):
    body = {"consents": [{"type": "terms", "version": "1999-01-01"}]}
    r = await client.post("/api/v1/consents", json=body, headers=auth("a@x.com"))
    assert r.status_code == 409
    assert r.json()["error"]["details"]["current_version"] == "2026-12-16"


async def test_consents_are_recorded_once(client, db):
    body = {"consents": [{"type": "terms", "version": "2026-12-16"}]}
    for _ in range(2):
        r = await client.post("/api/v1/consents", json=body, headers=auth("a@x.com"))
        assert r.status_code == 204
    me = (await _me(client, auth("a@x.com"))).json()
    assert me["consents_accepted"]["terms"] is True
    assert me["consents_accepted"]["privacy"] is False
    with psycopg.connect(_plain(db)) as conn:
        n = conn.execute("SELECT count(*) FROM consents").fetchone()[0]
        ip = conn.execute("SELECT ip_address FROM consents").fetchone()[0]
    assert n == 1
    assert ip is not None


async def test_validation_errors_have_consistent_shape(client, db):
    r = await client.post("/api/v1/consents", json={"consents": []}, headers=auth("a@x.com"))
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "validation_error"
    assert err["details"][0]["field"] == "consents"
