"""Resume text extraction, embeddings and background AI parsing."""

import psycopg

from app.providers.llm import LLMInvalidOutput, LLMRateLimited
from tests.conftest import _plain, auth, make_pdf, make_student, run_jobs

STUDENT = "asha@iitb.ac.in"
RESUME = make_pdf("Asha Rao\nSkills: Python, SQL, Docker\nProject: Flask API for orders")


def _q(db, sql):
    with psycopg.connect(_plain(db), autocommit=True) as conn:
        cur = conn.execute(sql)
        return cur.fetchall() if cur.description else []


async def _upload(client, data=RESUME):
    files = {"file": ("cv.pdf", data, "application/pdf")}
    return await client.post("/api/v1/students/me/resume", files=files, headers=auth(STUDENT))


async def test_upload_extracts_text_embeds_and_parses_in_background(client, db, fake_llm):
    await make_student(client, STUDENT)
    r = await _upload(client)
    assert r.status_code == 200
    assert r.json()["resume_parse_status"] == "pending"
    text, has_embedding = _q(
        db, "SELECT resume_text, resume_embedding IS NOT NULL FROM student_profiles"
    )[0]
    assert "Python, SQL, Docker" in text
    assert has_embedding

    assert await run_jobs() == 1
    profile = (await client.get("/api/v1/students/me", headers=auth(STUDENT))).json()
    assert profile["resume_parse_status"] == "done"
    assert profile["resume_parsed"]["skills"] == ["Python", "SQL", "Flask", "Docker"]
    # Suggestions only: the student's own skills are untouched.
    assert profile["skills"] == []
    # The resume text was fenced as untrusted data.
    call = next(c for c in fake_llm.calls if c["purpose"] == "resume_parse")
    assert call["user"].startswith("<resume>")


async def test_scanned_pdf_without_text_is_not_sent_to_the_ai(client, db, fake_llm):
    await make_student(client, STUDENT)
    r = await _upload(client, make_pdf(""))
    assert r.json()["resume_parse_status"] == "no_text"
    assert await run_jobs() == 0
    assert fake_llm.calls == []


async def test_invalid_parse_twice_marks_failed(client, db, fake_llm):
    await make_student(client, STUDENT)
    fake_llm.script["resume_parse"] = [
        LLMInvalidOutput("x"),
        {"education": [{"graduation_year": 5000}]},
    ]
    await _upload(client)
    await run_jobs()
    assert _q(db, "SELECT resume_parse_status FROM student_profiles") == [("failed",)]


async def test_rate_limited_parse_retries_later(client, db, fake_llm):
    await make_student(client, STUDENT)
    fake_llm.script["resume_parse"] = [LLMRateLimited(30)]
    await _upload(client)
    assert await run_jobs() == 1
    assert _q(db, "SELECT status FROM background_jobs") == [("queued",)]
    _q(db, "UPDATE background_jobs SET run_at = now()")
    await run_jobs()
    assert _q(db, "SELECT resume_parse_status FROM student_profiles") == [("done",)]


async def test_reupload_resets_parsing(client, db):
    await make_student(client, STUDENT)
    await _upload(client)
    await run_jobs()
    r = await _upload(client, make_pdf("New resume\nSkills: Java"))
    assert r.json()["resume_parse_status"] == "pending"
    assert r.json()["resume_parsed"] is None
    await run_jobs()
    profile = (await client.get("/api/v1/students/me", headers=auth(STUDENT))).json()
    assert profile["resume_parsed"]["skills"] == ["Java"]


async def test_job_embedding_is_computed(client, db):
    from tests.conftest import make_live_job

    await make_live_job(client, "hr@acme.example.com")
    assert _q(db, "SELECT job_embedding IS NOT NULL FROM jobs") == [(True,)]
