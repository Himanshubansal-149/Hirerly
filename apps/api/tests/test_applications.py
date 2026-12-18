"""The apply flow, the status state machine, contact-detail hiding and ownership."""

import pytest

from app.services.applications import COMPANY_TRANSITIONS, can_company_set
from tests.conftest import (
    ADMIN_EMAIL,
    apply,
    auth,
    create_job,
    make_applicant,
    make_approved_company,
    make_company,
    make_live_job,
    make_student,
)

HR = "hr@acme.example.com"
OTHER = "hr@other.example.com"
STUDENT = "asha@iitb.ac.in"


async def _applicants(client, job_id, email=HR, **params):
    r = await client.get(
        f"/api/v1/companies/me/jobs/{job_id}/applicants", params=params, headers=auth(email)
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _set(client, app_id, status, email=HR):
    return await client.patch(
        f"/api/v1/applications/{app_id}/status", json={"status": status}, headers=auth(email)
    )


# ---- End to end ---------------------------------------------------------------------------


async def test_end_to_end_apply_flow(client, db, fake_storage):
    job = await make_live_job(client, HR)
    await make_applicant(
        client, STUDENT, full_name="Asha Rao", phone="+91 98765 43210", skills=["Python", "SQL"]
    )

    r = await apply(client, STUDENT, job["id"])
    assert r.status_code == 201, r.text
    app_id = r.json()["id"]
    assert r.json()["status"] == "applied"

    # The student sees it in their list.
    mine = (await client.get("/api/v1/students/me/applications", headers=auth(STUDENT))).json()
    assert mine["total"] == 1
    assert mine["items"][0]["job_title"] == job["title"]
    assert mine["items"][0]["company_name"].startswith("Company of")

    # The company sees the applicant, without contact details.
    page = await _applicants(client, job["id"])
    assert page["total"] == 1
    a = page["items"][0]
    assert a["student"]["full_name"] == "Asha Rao"
    assert a["student"]["college_verified"] is True
    assert a["student"]["has_resume"] is True
    assert a["contact_visible"] is False
    assert a["student"]["email"] is None
    assert a["student"]["phone"] is None
    assert 0 <= a["match_score"] <= 100  # computed at apply time (Phase 3)

    # Count on the company job list.
    jobs = (await client.get("/api/v1/companies/me/jobs", headers=auth(HR))).json()
    assert jobs["items"][0]["applicant_count"] == 1

    # The company opens the resume through a short-lived link.
    r = await client.get(f"/api/v1/applications/{app_id}/resume-url", headers=auth(HR))
    assert r.status_code == 200
    assert r.json()["expires_in"] == 300

    # Shortlisting reveals contact details.
    r = await _set(client, app_id, "shortlisted")
    assert r.status_code == 200
    a = (await _applicants(client, job["id"]))["items"][0]
    assert a["contact_visible"] is True
    assert a["student"]["email"] == STUDENT
    assert a["student"]["phone"] == "+91 98765 43210"

    assert (await _set(client, app_id, "contacted")).status_code == 200
    mine = (await client.get("/api/v1/students/me/applications", headers=auth(STUDENT))).json()
    assert mine["items"][0]["status"] == "contacted"


# ---- Apply rules ----------------------------------------------------------------------------


async def test_cannot_apply_twice(client, db):
    job = await make_live_job(client, HR)
    await make_applicant(client, STUDENT)
    assert (await apply(client, STUDENT, job["id"])).status_code == 201
    r = await apply(client, STUDENT, job["id"])
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "already_applied"


async def test_apply_needs_profile_and_resume(client, db):
    job = await make_live_job(client, HR)
    await make_student(client, "noresume@x.com")
    r = await apply(client, "noresume@x.com", job["id"])
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "resume_required"


async def test_only_students_can_apply(client, db):
    job = await make_live_job(client, HR)
    assert (await apply(client, HR, job["id"])).status_code == 403
    assert (await apply(client, ADMIN_EMAIL, job["id"])).status_code == 403
    assert (await apply(client, "norole@x.com", job["id"])).status_code == 403
    r = await client.post(f"/api/v1/jobs/{job['id']}/apply")
    assert r.status_code == 401


async def test_cannot_apply_to_unpublished_or_closed_jobs(client, db):
    await make_approved_company(client, HR)
    draft = await create_job(client, HR)
    await make_applicant(client, STUDENT)
    assert (await apply(client, STUDENT, draft["id"])).status_code == 404

    live = await make_live_job(client, HR)
    await client.post(f"/api/v1/jobs/{live['id']}/close", headers=auth(HR))
    assert (await apply(client, STUDENT, live["id"])).status_code == 404


async def test_apply_is_rate_limited(client, db, app):
    from app.core.rate_limit import RateLimiter

    class SetupFriendlyLimiter(RateLimiter):
        # Creating 31 jobs for the setup must not trip the job-creation limit.
        def hit(self, key, limit, window_seconds):
            return key.startswith("job_create") or super().hit(key, limit, window_seconds)

    app.state.rate_limiter = SetupFriendlyLimiter()
    await make_applicant(client, STUDENT)
    job_ids = [(await make_live_job(client, HR, title=f"Role {i}"))["id"] for i in range(31)]
    codes = [(await apply(client, STUDENT, jid)).status_code for jid in job_ids]
    assert codes[:30] == [201] * 30
    assert codes[30] == 429


# ---- Ownership ------------------------------------------------------------------------------


async def test_company_cannot_see_or_act_on_other_companies_applicants(client, db):
    job = await make_live_job(client, HR)
    await make_applicant(client, STUDENT)
    app_id = (await apply(client, STUDENT, job["id"])).json()["id"]
    await make_approved_company(client, OTHER, name="Other Co")

    r = await client.get(f"/api/v1/companies/me/jobs/{job['id']}/applicants", headers=auth(OTHER))
    assert r.status_code == 404
    assert (await _set(client, app_id, "shortlisted", email=OTHER)).status_code == 404
    r = await client.get(f"/api/v1/applications/{app_id}/resume-url", headers=auth(OTHER))
    assert r.status_code == 404


async def test_pending_company_cannot_view_applicants(client, db):
    job = await make_live_job(client, HR)
    await make_company(client, OTHER, name="Pending Co")
    r = await client.get(f"/api/v1/companies/me/jobs/{job['id']}/applicants", headers=auth(OTHER))
    assert r.status_code == 403


async def test_students_cannot_change_status_or_see_applicants(client, db):
    job = await make_live_job(client, HR)
    await make_applicant(client, STUDENT)
    app_id = (await apply(client, STUDENT, job["id"])).json()["id"]
    assert (await _set(client, app_id, "shortlisted", email=STUDENT)).status_code == 403
    r = await client.get(f"/api/v1/applications/{app_id}/resume-url", headers=auth(STUDENT))
    assert r.status_code == 403
    r = await client.get(f"/api/v1/companies/me/jobs/{job['id']}/applicants", headers=auth(STUDENT))
    assert r.status_code == 403


async def test_students_only_see_and_withdraw_their_own_applications(client, db):
    job = await make_live_job(client, HR)
    await make_applicant(client, STUDENT)
    await make_applicant(client, "other@x.com")
    app_id = (await apply(client, STUDENT, job["id"])).json()["id"]

    theirs = await client.get("/api/v1/students/me/applications", headers=auth("other@x.com"))
    assert theirs.json()["total"] == 0
    r = await client.post(f"/api/v1/applications/{app_id}/withdraw", headers=auth("other@x.com"))
    assert r.status_code == 404


# ---- State machine --------------------------------------------------------------------------


async def test_withdraw_hides_applicant_and_freezes_status(client, db):
    job = await make_live_job(client, HR)
    await make_applicant(client, STUDENT)
    app_id = (await apply(client, STUDENT, job["id"])).json()["id"]

    r = await client.post(f"/api/v1/applications/{app_id}/withdraw", headers=auth(STUDENT))
    assert r.status_code == 200
    assert r.json()["status"] == "withdrawn"
    assert (await _applicants(client, job["id"]))["total"] == 0
    assert (await _applicants(client, job["id"], status="withdrawn"))["total"] == 1
    assert (await _set(client, app_id, "shortlisted")).status_code == 409
    r = await client.post(f"/api/v1/applications/{app_id}/withdraw", headers=auth(STUDENT))
    assert r.status_code == 409
    # Re-applying after withdrawing is not allowed (one application per job).
    assert (await apply(client, STUDENT, job["id"])).status_code == 409


async def test_invalid_transitions_are_rejected(client, db):
    job = await make_live_job(client, HR)
    await make_applicant(client, STUDENT)
    app_id = (await apply(client, STUDENT, job["id"])).json()["id"]

    r = await _set(client, app_id, "contacted")  # must shortlist first
    assert r.status_code == 409
    assert r.json()["error"]["details"] == {"from": "applied", "to": "contacted"}
    r = await _set(client, app_id, "withdrawn")  # companies cannot withdraw
    assert r.status_code == 422
    assert (await _set(client, app_id, "rejected")).status_code == 200
    assert (await _set(client, app_id, "shortlisted")).status_code == 200  # reconsidered


async def test_status_changes_on_removed_jobs_are_blocked(client, db):
    job = await make_live_job(client, HR)
    await make_applicant(client, STUDENT)
    app_id = (await apply(client, STUDENT, job["id"])).json()["id"]
    await client.post(
        f"/api/v1/admin/jobs/{job['id']}/remove", json={"reason": "spam"}, headers=auth(ADMIN_EMAIL)
    )
    r = await _set(client, app_id, "shortlisted")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "job_removed"


@pytest.mark.parametrize(
    ("current", "new", "allowed"),
    [
        ("applied", "shortlisted", True),
        ("applied", "rejected", True),
        ("applied", "contacted", False),
        ("interview_pending", "shortlisted", False),
        ("interview_pending", "rejected", True),
        ("interview_completed", "shortlisted", True),
        ("shortlisted", "contacted", True),
        ("shortlisted", "applied", False),
        ("contacted", "rejected", True),
        ("contacted", "shortlisted", False),
        ("rejected", "shortlisted", True),
        ("withdrawn", "shortlisted", False),
        ("withdrawn", "rejected", False),
    ],
)
def test_company_transition_table(current, new, allowed):
    assert can_company_set(current, new) is allowed


def test_every_status_has_a_transition_entry():
    from app.db.models import APPLICATION_STATUSES

    assert set(COMPANY_TRANSITIONS) == set(APPLICATION_STATUSES)


async def test_ranking_puts_best_match_first(client, db):
    """Phase 3 fills match_score; ranking already honours it (then oldest first)."""
    import psycopg

    from tests.conftest import _plain

    job = await make_live_job(client, HR)
    ids = {}
    for name in ("first@x.com", "second@x.com", "third@x.com"):
        await make_applicant(client, name, full_name=name.split("@")[0].title())
        ids[name] = (await apply(client, name, job["id"])).json()["id"]
    with psycopg.connect(_plain(db), autocommit=True) as conn:
        conn.execute(
            "UPDATE applications SET match_score = 90 WHERE id = %s", (ids["third@x.com"],)
        )
        conn.execute(
            "UPDATE applications SET match_score = 70 WHERE id = %s", (ids["first@x.com"],)
        )
    order = [a["student"]["full_name"] for a in (await _applicants(client, job["id"]))["items"]]
    assert order == ["Third", "First", "Second"]
