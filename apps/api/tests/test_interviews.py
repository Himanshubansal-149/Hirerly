"""AI screening end to end with the fake LLM and fake embeddings."""

import psycopg

from app.core.config import get_settings
from app.providers.llm import LLMInvalidOutput, LLMRateLimited
from tests.conftest import (
    ADMIN_EMAIL,
    AI_CONSENT,
    LONG_ANSWER,
    _plain,
    apply,
    auth,
    invited,
    make_applicant,
    make_approved_company,
    make_live_job,
    run_jobs,
    screened_job,
)

HR = "hr@acme.example.com"
STUDENT = "asha@iitb.ac.in"


def _q(db, sql, *args):
    with psycopg.connect(_plain(db), autocommit=True) as conn:
        cur = conn.execute(sql, args)
        return cur.fetchall() if cur.description else []


async def _start(client, interview_id, email=STUDENT, body=AI_CONSENT):
    return await client.post(
        f"/api/v1/interviews/{interview_id}/start", json=body, headers=auth(email)
    )


async def _answer(client, interview_id, seq, text=LONG_ANSWER, email=STUDENT, **meta):
    body = {"question_sequence": seq, "answer": text, "time_taken_ms": 90_000, **meta}
    return await client.post(
        f"/api/v1/interviews/{interview_id}/answer", json=body, headers=auth(email)
    )


async def _complete(client, interview_id, email=STUDENT, text=LONG_ANSWER, **meta) -> dict:
    state = (await _start(client, interview_id, email)).json()
    while state["status"] == "in_progress":
        r = await _answer(
            client, interview_id, state["current_question"]["sequence"], text, email, **meta
        )
        assert r.status_code == 200, r.text
        state = r.json()
    return state


# ---- Invitations ----------------------------------------------------------------------------


async def test_high_match_gets_an_invite_with_breakdown(client, db):
    job = await screened_job(client, HR, match_threshold=0)
    app = await invited(client, STUDENT, job["id"], skills=["Python", "SQL"])
    assert app["status"] == "interview_pending"
    assert app["interview_status"] == "invited"
    breakdown = _q(db, "SELECT match_score, match_breakdown FROM applications")[0]
    assert 0 <= breakdown[0] <= 100
    assert breakdown[1]["matched_skills"] == ["Python", "SQL"]
    assert set(breakdown[1]["components"]) == {"skills", "semantic", "experience", "location"}


async def test_below_threshold_or_screening_off_means_no_interview(client, db):
    strict = await screened_job(client, HR, match_threshold=100, title="Strict Role")
    off = await make_live_job(client, HR, title="No Screening", screening_enabled=False)
    await make_applicant(client, STUDENT)
    for job in (strict, off):
        assert (await apply(client, STUDENT, job["id"])).json()["status"] == "applied"
    assert _q(db, "SELECT count(*) FROM interviews") == [(0,)]


async def test_matching_ranks_relevant_students_higher(client, db):
    job = await screened_job(
        client, HR, required_skills=["Python", "SQL", "PyTorch"], work_mode="remote", location=None
    )
    await make_applicant(
        client, "fit@x.com", skills=["Python", "SQL", "PyTorch"], graduation_year=2027
    )
    await make_applicant(client, "unfit@x.com", skills=["Accounting"], graduation_year=2015)
    await apply(client, "fit@x.com", job["id"])
    await apply(client, "unfit@x.com", job["id"])
    scores = dict(
        _q(
            db,
            "SELECT u.email, a.match_score FROM applications a JOIN users u ON u.id = a.student_id",
        )
    )
    assert scores["fit@x.com"] > scores["unfit@x.com"] + 30


# ---- Starting -------------------------------------------------------------------------------


async def test_start_requires_current_ai_consent(client, db, fake_llm):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    r = await _start(client, app["interview_id"], body={"consent_version": "1999-01-01"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "consent_version_mismatch"
    assert fake_llm.calls == []

    r = await _start(client, app["interview_id"])
    assert r.status_code == 200, r.text
    state = r.json()
    assert state["status"] == "in_progress"
    assert state["current_question"] == {
        "sequence": 1,
        "number": 1,
        "is_followup": False,
        "text": state["current_question"]["text"],
    }
    assert state["question_count"] == 3
    assert _q(db, "SELECT type, version FROM consents WHERE type = 'ai_interview'") == [
        ("ai_interview", "2026-12-16")
    ]

    # Starting again (refresh, double click) returns the same state without a new LLM call.
    again = (await _start(client, app["interview_id"])).json()
    assert again["current_question"] == state["current_question"]
    assert len([c for c in fake_llm.calls if c["purpose"] == "interview_plan"]) == 1


async def test_plan_prompt_contains_no_identity(client, db, fake_llm):
    job = await screened_job(client, HR)
    app = await invited(
        client,
        STUDENT,
        job["id"],
        full_name="Asha Rao",
        college_name="IIT Bombay",
        phone="+91 98765 43210",
        skills=["Python"],
    )
    await _start(client, app["interview_id"])
    prompt = fake_llm.calls[0]["system"] + fake_llm.calls[0]["user"]
    for secret in ("Asha", "Rao", "IIT Bombay", "98765", STUDENT):
        assert secret not in prompt
    assert "Python" in prompt


async def test_invalid_plan_twice_keeps_the_invite(client, db, fake_llm):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    fake_llm.script["interview_plan"] = [LLMInvalidOutput("bad"), {"questions": []}]
    r = await _start(client, app["interview_id"])
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "ai_unavailable"
    state = (
        await client.get(f"/api/v1/interviews/{app['interview_id']}", headers=auth(STUDENT))
    ).json()
    assert state["status"] == "invited"
    # It works on the next try.
    assert (await _start(client, app["interview_id"])).json()["status"] == "in_progress"


async def test_rate_limited_plan_asks_to_retry(client, db, fake_llm):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    fake_llm.script["interview_plan"] = [LLMRateLimited(40)]
    r = await _start(client, app["interview_id"])
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "ai_busy"


async def test_daily_interview_limit(client, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_interviews_per_day", 1)
    job = await screened_job(client, HR)
    a1 = await invited(client, "one@x.com", job["id"])
    a2 = await invited(client, "two@x.com", job["id"])
    assert (await _start(client, a1["interview_id"], "one@x.com")).status_code == 200
    for _ in range(2):
        r = await _start(client, a2["interview_id"], "two@x.com")
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "ai_capacity_reached"
    # The admin is alerted once per day, and the invite stays valid.
    assert _q(db, "SELECT count(*) FROM audit_log WHERE action = 'ai.daily_limit_reached'") == [
        (1,)
    ]
    assert _q(db, "SELECT status FROM interviews WHERE id = %s", a2["interview_id"]) == [
        ("invited",)
    ]


async def test_daily_spend_cap(client, db, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_input_price_inr_per_mtok", 1_000_000.0)  # ₹1 per token
    monkeypatch.setattr(s, "daily_ai_spend_cap_inr", 5.0)
    job = await screened_job(client, HR)
    a1 = await invited(client, "one@x.com", job["id"])
    a2 = await invited(client, "two@x.com", job["id"])
    assert (await _start(client, a1["interview_id"], "one@x.com")).status_code == 200
    r = await _start(client, a2["interview_id"], "two@x.com")
    assert r.json()["error"]["code"] == "ai_capacity_reached"


# ---- Answering ------------------------------------------------------------------------------


async def test_full_interview_scorecard_and_company_view(client, db, fake_llm):
    job = await screened_job(client, HR, interview_question_count=3)
    app = await invited(client, STUDENT, job["id"], full_name="Asha Rao")
    iid = app["interview_id"]
    state = await _complete(client, iid)
    assert state["status"] == "completed"
    assert state["current_question"] is None

    apps = (await client.get("/api/v1/students/me/applications", headers=auth(STUDENT))).json()
    assert apps["items"][0]["status"] == "interview_completed"

    # Scoring happens in the background.
    assert await run_jobs() == 1
    rows = _q(db, "SELECT overall_score, recommendation, rubric_version FROM scorecards")
    assert rows == [(70, "yes", "2026-12-v1")]

    r = await client.get(f"/api/v1/interviews/{iid}/scorecard", headers=auth(HR))
    assert r.status_code == 200
    body = r.json()
    assert body["scorecard"]["overall_score"] == 70
    assert "recommendation" in body["disclaimer"].lower()
    assert len([t for t in body["transcript"] if t["role"] == "candidate"]) == 3
    assert body["scorecard"]["dimension_scores"]["technical_knowledge"]["evidence"]

    # The applicant list shows the interview result.
    page = (
        await client.get(f"/api/v1/companies/me/jobs/{job['id']}/applicants", headers=auth(HR))
    ).json()
    assert page["items"][0]["interview"]["overall_score"] == 70
    assert page["items"][0]["interview"]["recommendation"] == "yes"

    # Tokens are logged per interview (₹0 on the free tier).
    tokens, cost = _q(
        db, "SELECT total_input_tokens + total_output_tokens, cost_estimate_inr FROM interviews"
    )[0]
    assert tokens > 0 and float(cost) == 0.0
    assert {r[0] for r in _q(db, "SELECT purpose FROM ai_usage")} == {"interview_plan", "scoring"}

    # One attempt only.
    assert (await _start(client, iid)).status_code == 409


async def test_vague_answers_get_one_followup_each(client, db):
    job = await screened_job(client, HR, interview_question_count=3)
    app = await invited(client, STUDENT, job["id"])
    iid = app["interview_id"]
    state = (await _start(client, iid)).json()

    state = (await _answer(client, iid, state["current_question"]["sequence"], "Not sure")).json()
    assert state["current_question"]["is_followup"] is True
    assert state["current_question"]["number"] == 1

    state = (
        await _answer(client, iid, state["current_question"]["sequence"], "Still not sure")
    ).json()
    assert state["current_question"]["is_followup"] is False
    assert state["current_question"]["number"] == 2


async def test_total_turns_are_capped(client, db):
    job = await screened_job(client, HR, interview_question_count=4)
    app = await invited(client, STUDENT, job["id"])
    state = await _complete(client, app["interview_id"], text="idk")
    assert state["status"] == "completed"
    turns = _q(db, "SELECT count(*) FROM interview_messages WHERE role = 'interviewer'")[0][0]
    assert turns == 4 + 3  # N questions + at most 3 follow-ups


async def test_answers_are_validated_and_saved_once(client, db):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    iid = app["interview_id"]
    state = (await _start(client, iid)).json()
    seq = state["current_question"]["sequence"]

    r = await _answer(client, iid, seq, "x" * 1501)
    assert r.status_code == 422
    assert (await _answer(client, iid, seq, "   ")).status_code == 422

    assert (await _answer(client, iid, seq)).status_code == 200
    r = await _answer(client, iid, seq)  # double submit of the same question
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "stale_question"
    assert _q(db, "SELECT count(*) FROM interview_messages WHERE role = 'candidate'") == [(1,)]


async def test_time_limit_ends_the_interview(client, db):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    iid = app["interview_id"]
    state = (await _start(client, iid)).json()
    _q(db, "UPDATE interviews SET expires_at = now() - interval '5 minutes'")
    r = await _answer(client, iid, state["current_question"]["sequence"])
    assert r.json()["status"] == "completed"
    assert _q(db, "SELECT end_reason FROM interviews") == [("time_limit",)]
    # The late answer is kept (and marked) so nothing the student wrote is lost.
    assert _q(db, "SELECT meta->>'late' FROM interview_messages WHERE role = 'candidate'") == [
        ("true",)
    ]


async def test_expired_invites_fall_back_to_normal_applications(client, db):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    _q(db, "UPDATE interviews SET invite_expires_at = now() - interval '1 minute'")
    state = (
        await client.get(f"/api/v1/interviews/{app['interview_id']}", headers=auth(STUDENT))
    ).json()
    assert state["status"] == "expired"
    assert _q(db, "SELECT status FROM applications") == [("applied",)]
    assert (await _start(client, app["interview_id"])).status_code == 409


async def test_sweep_expires_invites_and_closes_overdue_interviews(client, db):
    from app.db.session import get_sessionmaker
    from app.services.interviews import sweep

    job = await screened_job(client, HR)
    a1 = await invited(client, "one@x.com", job["id"])
    await invited(client, "two@x.com", job["id"])
    await _start(client, a1["interview_id"], "one@x.com")
    _q(
        db,
        "UPDATE interviews SET expires_at = now() - interval '1 hour' WHERE status = 'in_progress'",
    )
    _q(
        db,
        "UPDATE interviews SET invite_expires_at = now() - interval '1 hour' "
        "WHERE status = 'invited'",
    )
    async with get_sessionmaker()() as session:
        result = await sweep(session, get_settings())
    assert result == {"expired": 1, "timed_out": 1}
    assert sorted(r[0] for r in _q(db, "SELECT status FROM interviews")) == ["completed", "expired"]


# ---- Access control -------------------------------------------------------------------------


async def test_only_the_owner_student_can_take_the_interview(client, db):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    await make_applicant(client, "other@x.com")
    iid = app["interview_id"]
    assert (await _start(client, iid, "other@x.com")).status_code == 404
    assert (
        await client.get(f"/api/v1/interviews/{iid}", headers=auth("other@x.com"))
    ).status_code == 404
    assert (await client.get(f"/api/v1/interviews/{iid}", headers=auth(HR))).status_code == 403


async def test_only_the_hiring_company_sees_the_scorecard(client, db):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    await _complete(client, app["interview_id"])
    await run_jobs()
    await make_approved_company(client, "hr@other.com", name="Other Co")
    iid = app["interview_id"]
    assert (
        await client.get(f"/api/v1/interviews/{iid}/scorecard", headers=auth("hr@other.com"))
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/interviews/{iid}/scorecard", headers=auth(STUDENT))
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/interviews/{iid}/scorecard", headers=auth(HR))
    ).status_code == 200


# ---- Scoring --------------------------------------------------------------------------------


async def test_scoring_prompt_is_anonymised(client, db, fake_llm):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"], full_name="Asha Rao", college_name="IIT Bombay")
    leak = LONG_ANSWER + " I am Asha Rao from IIT Bombay, mail me at asha@iitb.ac.in."
    await _complete(client, app["interview_id"], text=leak)
    await run_jobs()
    scoring = next(c for c in fake_llm.calls if c["purpose"] == "scoring")
    for secret in ("Asha", "Rao", "Bombay", "asha@iitb.ac.in"):
        assert secret not in scoring["user"]
    assert "[redacted]" in scoring["user"]


async def test_scorecard_without_real_evidence_is_retried_then_sent_to_review(client, db, fake_llm):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    await _complete(client, app["interview_id"])
    made_up = {"score": 90, "evidence": ["they are a world-class engineer"]}
    bad = {
        "dimension_scores": {
            k: made_up
            for k in (
                "technical_knowledge",
                "problem_solving",
                "communication",
                "relevance_to_role",
            )
        },
        "strengths": [],
        "concerns": [],
        "summary": "Excellent candidate overall.",
    }
    fake_llm.script["scoring"] = [bad, bad]
    await run_jobs()
    assert _q(db, "SELECT scoring_status FROM interviews") == [("needs_review",)]
    assert _q(db, "SELECT count(*) FROM scorecards") == [(0,)]


async def test_scorecard_retry_succeeds(client, db, fake_llm):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    await _complete(client, app["interview_id"])
    fake_llm.script["scoring"] = [LLMInvalidOutput("not json")]
    await run_jobs()
    assert _q(db, "SELECT scoring_status FROM interviews") == [("done",)]


async def test_rate_limited_scoring_is_retried_later(client, db, fake_llm):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    await _complete(client, app["interview_id"])
    fake_llm.script["scoring"] = [LLMRateLimited(60)]
    assert await run_jobs() == 1
    status, attempts, later = _q(
        db, "SELECT status, attempts, run_at > now() + interval '50 seconds' FROM background_jobs"
    )[0]
    assert (status, attempts, later) == ("queued", 1, True)
    _q(db, "UPDATE background_jobs SET run_at = now()")
    await run_jobs()
    assert _q(db, "SELECT scoring_status FROM interviews") == [("done",)]


async def test_integrity_signals_flag_but_never_reject(client, db):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    iid = app["interview_id"]
    await _start(client, iid)
    for _ in range(6):
        await client.post(
            f"/api/v1/interviews/{iid}/events", json={"type": "tab_hidden"}, headers=auth(STUDENT)
        )
    await _complete(client, iid, paste_count=2, pasted_chars=len(LONG_ANSWER), time_taken_ms=1000)
    await run_jobs()
    status = _q(db, "SELECT status FROM interviews")[0][0]
    flags = _q(db, "SELECT integrity_flags FROM scorecards")[0][0]
    assert status == "flagged"
    assert {"tab_switches", "pasted_text"} <= {f["code"] for f in flags}
    # Still scored and still in the pipeline: the company decides.
    assert _q(db, "SELECT status FROM applications") == [("interview_completed",)]


async def test_admin_ai_usage_summary(client, db):
    job = await screened_job(client, HR)
    app = await invited(client, STUDENT, job["id"])
    await _complete(client, app["interview_id"])
    await run_jobs()
    r = await client.get("/api/v1/admin/ai-usage", headers=auth(ADMIN_EMAIL))
    body = r.json()
    assert body["interviews_started_today"] == 1
    assert body["calls_today"] == {"interview_plan": 1, "scoring": 1}
    assert body["interviews_completed_30d"] == 1
    assert (await client.get("/api/v1/admin/ai-usage", headers=auth(HR))).status_code == 403
