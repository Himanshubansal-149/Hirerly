"""Job CRUD, lifecycle, public visibility, search and admin removal."""

from datetime import UTC, datetime, timedelta

import psycopg

from tests.conftest import (
    ADMIN_EMAIL,
    JOB,
    _plain,
    auth,
    create_job,
    make_approved_company,
    make_company,
    make_live_job,
    make_student,
    publish,
)

HR = "hr@acme.example.com"
OTHER = "hr@other.example.com"


async def _public_ids(client, **params) -> list[str]:
    r = await client.get("/api/v1/jobs", params=params)
    assert r.status_code == 200, r.text
    return [j["id"] for j in r.json()["items"]]


async def test_pending_company_cannot_create_jobs(client, db):
    await make_company(client, HR)
    r = await client.post("/api/v1/jobs", json=JOB, headers=auth(HR))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "company_not_approved"


async def test_students_cannot_create_or_manage_jobs(client, db):
    await make_student(client, "s@x.com")
    assert (await client.post("/api/v1/jobs", json=JOB, headers=auth("s@x.com"))).status_code == 403
    job = await make_live_job(client, HR)
    for action in ("publish", "pause", "close"):
        r = await client.post(f"/api/v1/jobs/{job['id']}/{action}", headers=auth("s@x.com"))
        assert r.status_code == 403


async def test_new_job_is_a_hidden_draft(client, db):
    await make_approved_company(client, HR)
    job = await create_job(client, HR)
    assert job["status"] == "draft"
    assert job["published_at"] is None
    assert await _public_ids(client) == []
    assert (await client.get(f"/api/v1/jobs/{job['id']}")).status_code == 404


async def test_publish_makes_job_public_with_default_expiry(client, db):
    await make_approved_company(client, HR)
    job = await create_job(client, HR)
    published = await publish(client, HR, job["id"])
    assert published["status"] == "active"
    assert published["published_at"] is not None
    expires = datetime.fromisoformat(published["expires_at"])
    assert timedelta(days=29) < expires - datetime.now(UTC) <= timedelta(days=30)

    r = await client.get(f"/api/v1/jobs/{job['id']}")
    assert r.status_code == 200
    body = r.json()
    assert body["company"]["name"] == "Acme Labs"
    # Screening settings are private to the company.
    assert "match_threshold" not in body
    assert "interview_focus" not in body


async def test_pause_resume_close_lifecycle(client, db):
    job = await make_live_job(client, HR)
    jid = job["id"]
    r = await client.post(f"/api/v1/jobs/{jid}/pause", headers=auth(HR))
    assert r.json()["status"] == "paused"
    assert await _public_ids(client) == []

    resumed = await publish(client, HR, jid)
    assert resumed["status"] == "active"
    assert resumed["published_at"] == job["published_at"]  # first publish date kept

    r = await client.post(f"/api/v1/jobs/{jid}/close", headers=auth(HR))
    assert r.json()["status"] == "closed"
    assert await _public_ids(client) == []
    # Closed jobs cannot be reopened or edited.
    assert (await client.post(f"/api/v1/jobs/{jid}/publish", headers=auth(HR))).status_code == 409
    assert (await client.put(f"/api/v1/jobs/{jid}", json=JOB, headers=auth(HR))).status_code == 409
    assert (await client.post(f"/api/v1/jobs/{jid}/pause", headers=auth(HR))).status_code == 409


async def test_expired_jobs_are_hidden(client, db):
    job = await make_live_job(client, HR)
    with psycopg.connect(_plain(db), autocommit=True) as conn:
        conn.execute("UPDATE jobs SET expires_at = now() - interval '1 minute'")
    assert await _public_ids(client) == []
    assert (await client.get(f"/api/v1/jobs/{job['id']}")).status_code == 404


async def test_publish_rejects_past_expiry(client, db):
    await make_approved_company(client, HR)
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    job = await create_job(client, HR, expires_at=past)
    r = await client.post(f"/api/v1/jobs/{job['id']}/publish", headers=auth(HR))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "invalid_expiry"


async def test_jobs_of_suspended_companies_are_hidden(client, db):
    await make_live_job(client, HR)
    with psycopg.connect(_plain(db), autocommit=True) as conn:
        conn.execute("UPDATE companies SET status = 'suspended'")
    assert await _public_ids(client) == []


async def test_companies_cannot_touch_each_others_jobs(client, db):
    job = await make_live_job(client, HR)
    await make_approved_company(client, OTHER, name="Other Co")
    jid = job["id"]
    # 404, not 403: another company cannot even tell that the job id exists.
    assert (
        await client.put(f"/api/v1/jobs/{jid}", json=JOB, headers=auth(OTHER))
    ).status_code == 404
    for action in ("publish", "pause", "close"):
        r = await client.post(f"/api/v1/jobs/{jid}/{action}", headers=auth(OTHER))
        assert r.status_code == 404
    assert (
        await client.get(f"/api/v1/companies/me/jobs/{jid}", headers=auth(OTHER))
    ).status_code == 404
    r = await client.get(f"/api/v1/companies/me/jobs/{jid}/applicants", headers=auth(OTHER))
    assert r.status_code == 404
    mine = (await client.get("/api/v1/companies/me/jobs", headers=auth(OTHER))).json()
    assert mine["total"] == 0


async def test_company_job_list_includes_drafts_and_counts(client, db):
    await make_live_job(client, HR)
    await create_job(client, HR, title="Draft Role")
    r = await client.get("/api/v1/companies/me/jobs", headers=auth(HR))
    page = r.json()
    assert page["total"] == 2
    assert {j["status"] for j in page["items"]} == {"active", "draft"}
    assert all(j["applicant_count"] == 0 for j in page["items"])


async def test_job_validation(client, db):
    await make_approved_company(client, HR)
    bad = {
        **JOB,
        "title": "x",
        "description": "too short",
        "stipend_min": 50000,
        "stipend_max": 1000,
        "match_threshold": 150,
        "interview_question_count": 50,
        "job_type": "gig",
    }
    r = await client.post("/api/v1/jobs", json=bad, headers=auth(HR))
    assert r.status_code == 422
    fields = {d["field"] for d in r.json()["error"]["details"]}
    assert {
        "title",
        "description",
        "match_threshold",
        "interview_question_count",
        "job_type",
    } <= fields

    r = await client.post(
        "/api/v1/jobs", json={**JOB, "stipend_min": 50000, "stipend_max": 1000}, headers=auth(HR)
    )
    assert r.status_code == 422
    r = await client.post(
        "/api/v1/jobs", json={**JOB, "work_mode": "onsite", "location": None}, headers=auth(HR)
    )
    assert r.status_code == 422
    r = await client.post(
        "/api/v1/jobs", json={**JOB, "work_mode": "remote", "location": None}, headers=auth(HR)
    )
    assert r.status_code == 201


async def test_publishing_is_blocked_when_billing_flag_is_on(client, db, monkeypatch):
    from app.core.config import get_settings

    await make_approved_company(client, HR)
    job = await create_job(client, HR)
    monkeypatch.setattr(get_settings(), "billing_enabled", True)
    r = await client.post(f"/api/v1/jobs/{job['id']}/publish", headers=auth(HR))
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "billing_unavailable"


# ---- Search ---------------------------------------------------------------------------------


async def test_search_filters(client, db):
    await make_approved_company(client, HR)
    a = await create_job(client, HR, title="Backend Intern", required_skills=["Go", "SQL"],
                         work_mode="remote", location=None, job_type="internship")  # fmt: skip
    b = await create_job(client, HR, title="Data Analyst", required_skills=["Excel", "SQL"],
                         location="Pune", job_type="full_time", experience_level="0-1")  # fmt: skip
    c = await create_job(client, HR, title="ML Engineer", required_skills=["PyTorch"],
                         location="Blr", job_type="full_time", experience_level="1-3")  # fmt: skip
    for j in (a, b, c):
        await publish(client, HR, j["id"])

    assert set(await _public_ids(client)) == {a["id"], b["id"], c["id"]}
    assert await _public_ids(client, q="analyst") == [b["id"]]
    assert set(await _public_ids(client, q="acme")) == {a["id"], b["id"], c["id"]}  # company name
    assert await _public_ids(client, work_mode="remote") == [a["id"]]
    assert set(await _public_ids(client, job_type="full_time")) == {b["id"], c["id"]}
    assert await _public_ids(client, location="pune") == [b["id"]]
    assert await _public_ids(client, experience_level="1-3") == [c["id"]]
    assert set(await _public_ids(client, skills=["sql"])) == {a["id"], b["id"]}
    assert set(await _public_ids(client, skills=["pytorch", "go"])) == {a["id"], c["id"]}
    # LIKE wildcards in the query are treated literally.
    assert await _public_ids(client, q="%") == []


async def test_search_paginates_newest_first(client, db):
    await make_approved_company(client, HR)
    ids = []
    for i in range(3):
        j = await create_job(client, HR, title=f"Role {i}")
        await publish(client, HR, j["id"])
        ids.append(j["id"])
    r = await client.get("/api/v1/jobs", params={"limit": 2})
    page = r.json()
    assert page["total"] == 3
    assert [j["id"] for j in page["items"]] == [ids[2], ids[1]]
    r = await client.get("/api/v1/jobs", params={"limit": 2, "offset": 2})
    assert [j["id"] for j in r.json()["items"]] == [ids[0]]
    assert (await client.get("/api/v1/jobs", params={"limit": 500})).status_code == 422


# ---- Admin ----------------------------------------------------------------------------------


async def test_admin_can_remove_a_job(client, db):
    job = await make_live_job(client, HR)
    r = await client.post(
        f"/api/v1/admin/jobs/{job['id']}/remove",
        json={"reason": "Misleading stipend"},
        headers=auth(ADMIN_EMAIL),
    )
    assert r.status_code == 200
    assert r.json()["status"] == "removed"
    assert await _public_ids(client) == []
    # The company sees the reason and cannot revive the job.
    owner = (await client.get(f"/api/v1/companies/me/jobs/{job['id']}", headers=auth(HR))).json()
    assert owner["removed_reason"] == "Misleading stipend"
    assert (
        await client.post(f"/api/v1/jobs/{job['id']}/publish", headers=auth(HR))
    ).status_code == 409


async def test_only_admins_can_remove_jobs(client, db):
    job = await make_live_job(client, HR)
    r = await client.post(
        f"/api/v1/admin/jobs/{job['id']}/remove", json={"reason": "spam"}, headers=auth(HR)
    )
    assert r.status_code == 403
