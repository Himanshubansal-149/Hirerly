"""Email-domain helpers (pure functions, no I/O)."""

from urllib.parse import urlparse

# Suffixes used by Indian and international academic institutions.
_ACADEMIC_SUFFIXES = (".ac.in", ".edu.in", ".edu", ".ac.uk", ".edu.au")

FREE_EMAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "yahoo.co.in",
        "yahoo.in",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "msn.com",
        "icloud.com",
        "me.com",
        "rediffmail.com",
        "proton.me",
        "protonmail.com",
        "aol.com",
        "zoho.com",
        "gmx.com",
        "mail.com",
        "yandex.com",
    }
)


def email_domain(email: str) -> str:
    return email.rsplit("@", 1)[-1].strip().lower()


def is_academic_email(email: str) -> bool:
    domain = email_domain(email)
    return any(domain.endswith(s) for s in _ACADEMIC_SUFFIXES)


def is_free_email(email: str) -> bool:
    return email_domain(email) in FREE_EMAIL_DOMAINS


def _registrable(host: str) -> str:
    host = host.lower().removeprefix("www.")
    parts = host.split(".")
    # Keep 3 labels for two-part public suffixes such as .co.in / .org.in, else 2.
    if len(parts) >= 3 and parts[-2] in {"co", "org", "net", "gov", "ac", "edu"}:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def email_matches_website(email: str, website: str | None) -> bool:
    if not website:
        return False
    host = urlparse(website if "://" in website else f"https://{website}").hostname or ""
    return bool(host) and _registrable(email_domain(email)) == _registrable(host)
