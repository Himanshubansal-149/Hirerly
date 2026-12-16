"""Company signup, the approval gate and admin review."""

import psycopg

from tests.conftest import (
    ADMIN_EMAIL,
    _plain,
    accept_terms,
    approve,
    auth,
    make_company,
    make_student,
)

GATE = "/api/v1/_test/approved-company-only"
HR = "hr@acme.example.com"


async def test_company_registration_requires_consent(client, db):
    r = await client.post(
        "/api/v1/companies", json={"name": "Acme", "website": "https://acme.com"}, headers=auth(HR)
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "consent_required"


async def test_new_company_is_pending_and_blocked(client, db):
    company = await make_company(client, HR)
    assert company["status"] == "pending"

    me = (await client.get("/api/v1/me", headers=auth(HR))).json()
    assert me["role"] == "company"
    assert me["company"]["status"] == "pending"

    r = await client.get(GATE, headers=auth(HR))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "company_not_approved"


async def test_approved_company_passes_the_gate(client, db):
    company = await make_company(client, HR)
    await approve(client, company["id"])
    r = await client.get(GATE, headers=auth(HR))
    assert r.status_code == 200
    assert r.json()["company_id"] == company["id"]


async def test_rejected_company_stays_blocked_and_can_resubmit(client, db):
    company = await make_company(client, HR)
    r = await client.post(
        f"/api/v1/admin/companies/{company['id']}/reject",
        json={"reason": "Website does not exist"},
        headers=auth(ADMIN_EMAIL),
    )
    assert r.status_code == 200
    assert r.json()["status"] == "rejected"
    assert (await client.get(GATE, headers=auth(HR))).status_code == 403

    me = (await client.get("/api/v1/me", headers=auth(HR))).json()
    assert me["company"]["rejection_reason"] == "Website does not exist"

    r = await client.put(
        "/api/v1/companies/me",
        json={"name": "Acme Labs", "website": "https://acmelabs.in"},
        headers=auth(HR),
    )
    assert r.status_code == 200
    assert r.json()["status"] == "pending"
    assert r.json()["rejection_reason"] is None


async def test_suspended_company_is_blocked_everywhere(client, db):
    company = await make_company(client, HR)
    await approve(client, company["id"])
    with psycopg.connect(_plain(db), autocommit=True) as conn:
        conn.execute("UPDATE companies SET status = 'suspended'")
    for path in (GATE, "/api/v1/companies/me"):
        r = await client.get(path, headers=auth(HR))
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "company_suspended"


async def test_one_company_per_user(client, db):
    await make_company(client, HR)
    r = await client.post(
        "/api/v1/companies", json={"name": "Second", "website": "https://b.com"}, headers=auth(HR)
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "company_exists"


async def test_student_cannot_register_company_or_pass_gate(client, db):
    await make_student(client, "s@x.com")
    r = await client.post(
        "/api/v1/companies",
        json={"name": "Mine", "website": "https://mine.com"},
        headers=auth("s@x.com"),
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "role_conflict"
    assert (await client.get(GATE, headers=auth("s@x.com"))).status_code == 403
    assert (await client.get("/api/v1/companies/me", headers=auth("s@x.com"))).status_code == 403


async def test_companies_only_see_their_own_company(client, db):
    a = await make_company(client, "hr@a.com", name="Company A")
    b = await make_company(client, "hr@b.com", name="Company B")
    ra = (await client.get("/api/v1/companies/me", headers=auth("hr@a.com"))).json()
    rb = (await client.get("/api/v1/companies/me", headers=auth("hr@b.com"))).json()
    assert ra["id"] == a["id"]
    assert rb["id"] == b["id"]

    # B editing "me" only ever changes B.
    await client.put(
        "/api/v1/companies/me",
        json={"name": "B renamed", "website": "https://b.com"},
        headers=auth("hr@b.com"),
    )
    ra = (await client.get("/api/v1/companies/me", headers=auth("hr@a.com"))).json()
    assert ra["name"] == "Company A"


async def test_company_validation(client, db):
    await accept_terms(client, HR)
    r = await client.post(
        "/api/v1/companies",
        json={"name": "A", "website": "not a url", "size": "huge", "gst_number": "123"},
        headers=auth(HR),
    )
    assert r.status_code == 422
    fields = {d["field"] for d in r.json()["error"]["details"]}
    assert {"name", "website", "size", "gst_number"} <= fields


async def test_valid_gstin_is_accepted_and_uppercased(client, db):
    await accept_terms(client, HR)
    r = await client.post(
        "/api/v1/companies",
        json={"name": "Acme", "website": "https://acme.com", "gst_number": "27aapfu0939f1zv"},
        headers=auth(HR),
    )
    assert r.status_code == 201
    assert r.json()["gst_number"] == "27AAPFU0939F1ZV"


# ---- Admin ----------------------------------------------------------------------------------


async def test_non_admins_cannot_use_admin_endpoints(client, db):
    company = await make_company(client, HR)
    await make_student(client, "s@x.com")
    for email in (HR, "s@x.com", "nobody@x.com"):
        r = await client.get("/api/v1/admin/companies", headers=auth(email))
        assert r.status_code == 403
        r = await client.post(
            f"/api/v1/admin/companies/{company['id']}/approve", headers=auth(email)
        )
        assert r.status_code == 403
    # A company can never approve itself.
    assert (await client.get(GATE, headers=auth(HR))).status_code == 403


async def test_admin_lists_pending_companies_with_signals(client, db):
    await make_company(client, "founder@gmail.com", name="Free Mail Co")
    await make_company(client, "hr@acme.example.com", name="Acme")
    r = await client.get("/api/v1/admin/companies?status=pending", headers=auth(ADMIN_EMAIL))
    assert r.status_code == 200
    page = r.json()
    assert page["total"] == 2
    by_name = {c["name"]: c for c in page["items"]}
    assert by_name["Free Mail Co"]["owner_uses_free_email"] is True
    assert by_name["Acme"]["owner_email_matches_website"] is True
    assert by_name["Acme"]["owner_email"] == "hr@acme.example.com"


async def test_admin_list_paginates(client, db):
    for i in range(3):
        await make_company(client, f"hr{i}@c{i}.com", name=f"Company {i}")
    r = await client.get("/api/v1/admin/companies?limit=2&offset=0", headers=auth(ADMIN_EMAIL))
    assert len(r.json()["items"]) == 2
    assert r.json()["total"] == 3
    r = await client.get("/api/v1/admin/companies?limit=2&offset=2", headers=auth(ADMIN_EMAIL))
    assert len(r.json()["items"]) == 1
    r = await client.get("/api/v1/admin/companies?limit=500", headers=auth(ADMIN_EMAIL))
    assert r.status_code == 422


async def test_only_pending_companies_can_be_reviewed(client, db):
    company = await make_company(client, HR)
    await approve(client, company["id"])
    r = await client.post(
        f"/api/v1/admin/companies/{company['id']}/reject",
        json={"reason": "changed my mind"},
        headers=auth(ADMIN_EMAIL),
    )
    assert r.status_code == 409
    r = await client.post(
        "/api/v1/admin/companies/00000000-0000-0000-0000-000000000000/approve",
        headers=auth(ADMIN_EMAIL),
    )
    assert r.status_code == 404


async def test_admin_actions_are_audited(client, db):
    company = await make_company(client, HR)
    await approve(client, company["id"])
    with psycopg.connect(_plain(db)) as conn:
        actions = [
            row[0]
            for row in conn.execute("SELECT action FROM audit_log ORDER BY created_at").fetchall()
        ]
    assert "admin.bootstrapped" in actions
    assert "company.registered" in actions
    assert "company.approved" in actions
