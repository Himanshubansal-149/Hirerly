"""Student profiles, resume uploads and data isolation."""

import psycopg

from tests.conftest import _plain, accept_terms, auth, make_company, make_student, user_id_for

PDF = b"%PDF-1.7\n1 0 obj << /Type /Catalog >> endobj\ntrailer << >>\n%%EOF\n"


def _upload(client, email, data=PDF, filename="My Resume.pdf", content_type="application/pdf"):
    files = {"file": (filename, data, content_type)}
    return client.post("/api/v1/students/me/resume", files=files, headers=auth(email))


async def test_profile_requires_consent(client, db):
    r = await client.put("/api/v1/students/me", json={"full_name": "Asha"}, headers=auth("s@x.com"))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "consent_required"
    assert set(r.json()["error"]["details"]["missing"]) == {"terms", "privacy"}


async def test_create_profile_makes_user_a_student(client, db):
    profile = await make_student(
        client,
        "s@x.com",
        skills=["Python", " python ", "SQL", "React  Native"],
        graduation_year=2027,
        links={"github": "https://github.com/asha"},
    )
    assert profile["skills"] == ["Python", "SQL", "React Native"]
    assert profile["college_verified"] is False
    me = (await client.get("/api/v1/me", headers=auth("s@x.com"))).json()
    assert me["role"] == "student"
    assert me["has_student_profile"] is True


async def test_academic_signup_email_gives_verified_badge(client, db):
    profile = await make_student(client, "asha@iitb.ac.in", college_email="other@gmail.com")
    assert profile["college_verified"] is True
    assert profile["college_email"] == "asha@iitb.ac.in"


async def test_typed_college_email_is_not_verified(client, db):
    profile = await make_student(client, "asha@gmail.com", college_email="Asha@IITB.ac.in")
    assert profile["college_verified"] is False
    assert profile["college_email"] == "asha@iitb.ac.in"


async def test_profile_validation(client, db):
    await accept_terms(client, "s@x.com")
    bad = {
        "full_name": "A",
        "graduation_year": 1800,
        "cgpa": 11,
        "phone": "call me",
        "links": {"github": "https://gitlab.com/x"},
    }
    r = await client.put("/api/v1/students/me", json=bad, headers=auth("s@x.com"))
    assert r.status_code == 422
    fields = {d["field"] for d in r.json()["error"]["details"]}
    assert {"full_name", "graduation_year", "cgpa", "phone", "links.github"} <= fields


async def test_students_only_see_their_own_profile(client, db):
    await make_student(client, "a@x.com", full_name="Student A")
    await accept_terms(client, "b@x.com")
    await client.put(
        "/api/v1/students/me", json={"full_name": "Student B"}, headers=auth("b@x.com")
    )

    a = (await client.get("/api/v1/students/me", headers=auth("a@x.com"))).json()
    b = (await client.get("/api/v1/students/me", headers=auth("b@x.com"))).json()
    assert a["full_name"] == "Student A"
    assert b["full_name"] == "Student B"

    # Updating as B never touches A's row.
    await client.put("/api/v1/students/me", json={"full_name": "B again"}, headers=auth("b@x.com"))
    a2 = (await client.get("/api/v1/students/me", headers=auth("a@x.com"))).json()
    assert a2["full_name"] == "Student A"


async def test_company_user_cannot_create_student_profile(client, db):
    await make_company(client, "hr@acme.example.com")
    r = await client.put(
        "/api/v1/students/me", json={"full_name": "Sneaky"}, headers=auth("hr@acme.example.com")
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "role_conflict"


async def test_non_students_cannot_read_student_endpoints(client, db):
    await make_company(client, "hr@acme.example.com")
    for path in ("/api/v1/students/me", "/api/v1/students/me/resume-url"):
        r = await client.get(path, headers=auth("hr@acme.example.com"))
        assert r.status_code == 403


async def test_resume_upload_and_replace(client, db, fake_storage):
    await make_student(client, "s@x.com")
    r = await _upload(client, "s@x.com", filename="../../etc/My Résumé.pdf")
    assert r.status_code == 200, r.text
    assert r.json()["resume_filename"] == "My Rsum.pdf"
    assert r.json()["profile_completeness"] >= 30
    first = list(fake_storage.files)
    assert len(first) == 1
    bucket, path = first[0]
    assert bucket == "resumes"
    assert path.startswith(f"{user_id_for('s@x.com')}/")

    r = await _upload(client, "s@x.com")
    assert r.status_code == 200
    assert len(fake_storage.files) == 1  # old file deleted
    assert list(fake_storage.files) != first

    url = await client.get("/api/v1/students/me/resume-url", headers=auth("s@x.com"))
    assert url.status_code == 200
    assert url.json()["expires_in"] == 300


async def test_resume_upload_needs_profile(client, db):
    await make_student(client, "s@x.com")
    with psycopg.connect(_plain(db), autocommit=True) as conn:
        conn.execute("DELETE FROM student_profiles")
    r = await _upload(client, "s@x.com")
    assert r.status_code == 409


async def test_resume_rejects_bad_files(client, db, app):
    await make_student(client, "s@x.com")
    cases = [
        (b"", "application/pdf", 400, "empty_file"),
        (b"hello world", "application/pdf", 415, "not_a_pdf"),
        (PDF, "image/png", 415, "not_a_pdf"),
        (PDF + b"/JS (app.alert(1))", "application/pdf", 400, "pdf_not_allowed"),
        (PDF + b"/OpenAction << /S /JavaScript >>", "application/pdf", 400, "pdf_not_allowed"),
        (PDF + b"/Encrypt 5 0 R", "application/pdf", 400, "pdf_encrypted"),
        (PDF + b"0" * (5 * 1024 * 1024), "application/pdf", 413, "file_too_large"),
    ]
    for data, ctype, status, code in cases:
        r = await _upload(client, "s@x.com", data=data, content_type=ctype)
        assert r.status_code == status, (code, r.text)
        assert r.json()["error"]["code"] == code


async def test_resume_upload_storage_failure_is_502(client, db, fake_storage):
    await make_student(client, "s@x.com")
    fake_storage.fail = True
    r = await _upload(client, "s@x.com")
    assert r.status_code == 502
    profile = (await client.get("/api/v1/students/me", headers=auth("s@x.com"))).json()
    assert profile["resume_filename"] is None


async def test_resume_upload_is_rate_limited(client, db):
    await make_student(client, "s@x.com")
    codes = [(await _upload(client, "s@x.com")).status_code for _ in range(11)]
    assert codes[:10] == [200] * 10
    assert codes[10] == 429
