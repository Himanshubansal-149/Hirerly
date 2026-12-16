"""Pure business-logic tests (no database)."""

import pytest

from app.core.rate_limit import RateLimiter
from app.db.models import StudentProfile
from app.schemas.common import normalise_tags
from app.services.emails import email_matches_website, is_academic_email, is_free_email
from app.services.students import profile_completeness, safe_filename


@pytest.mark.parametrize(
    ("email", "expected"),
    [
        ("a@iitb.ac.in", True),
        ("a@students.vit.ac.in", True),
        ("a@srmist.edu.in", True),
        ("a@mit.edu", True),
        ("a@gmail.com", False),
        ("a@acin.com", False),
        ("a@edu.com", False),
    ],
)
def test_is_academic_email(email, expected):
    assert is_academic_email(email) is expected


def test_free_email():
    assert is_free_email("x@Gmail.com")
    assert not is_free_email("x@acme.in")


@pytest.mark.parametrize(
    ("email", "website", "expected"),
    [
        ("hr@acme.com", "https://www.acme.com", True),
        ("hr@careers.acme.com", "https://acme.com/jobs", True),
        ("hr@acme.co.in", "https://acme.co.in", True),
        ("hr@other.co.in", "https://acme.co.in", False),
        ("hr@gmail.com", "https://acme.com", False),
        ("hr@acme.com", None, False),
    ],
)
def test_email_matches_website(email, website, expected):
    assert email_matches_website(email, website) is expected


def test_normalise_tags():
    assert normalise_tags(
        [" Python", "python", "", "Machine   Learning"], max_items=5, max_len=50
    ) == [
        "Python",
        "Machine Learning",
    ]
    with pytest.raises(ValueError):
        normalise_tags(["a", "b", "c"], max_items=2, max_len=50)
    with pytest.raises(ValueError):
        normalise_tags(["x" * 51], max_items=5, max_len=50)


def test_profile_completeness_bounds():
    empty = StudentProfile(full_name="", skills=[], projects=[], links={}, preferred_roles=[])
    assert profile_completeness(empty) == 0
    full = StudentProfile(
        full_name="Asha",
        phone="+91 98765 43210",
        college_name="IIT",
        degree="B.Tech",
        branch="CSE",
        graduation_year=2027,
        skills=["a", "b", "c"],
        projects=[{"title": "x"}],
        links={"github": "https://github.com/a"},
        resume_path="u/r.pdf",
        preferred_roles=["ML Intern"],
    )
    assert profile_completeness(full) == 100
    full.skills = ["a", "b"]  # fewer than 3 skills earns no skill credit
    assert profile_completeness(full) == 85


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("resume.pdf", "resume.pdf"),
        ("C:\\Users\\me\\CV final.PDF", "CV final.PDF"),
        ("../../etc/passwd", "passwd.pdf"),
        ("<script>.pdf", "script.pdf"),
        (None, "resume.pdf"),
        ("", "resume.pdf"),
    ],
)
def test_safe_filename(name, expected):
    assert safe_filename(name) == expected


def test_rate_limiter_window():
    now = [0.0]
    limiter = RateLimiter(clock=lambda: now[0])
    assert all(limiter.hit("k", 3, 60) for _ in range(3))
    assert not limiter.hit("k", 3, 60)
    assert limiter.hit("other", 3, 60)
    now[0] = 61
    assert limiter.hit("k", 3, 60)
