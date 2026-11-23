"""Normalizers and validators for names, URLs, emails and phones.

Everything here is deterministic (no LLM): the same input always
produces the same output, which is what makes the duplicate detection
and the contact validation auditable.
"""

import re
from urllib.parse import urlparse

# A pragmatic email check: local@domain.tld with a real TLD. Rejects
# the obvious fakes (no @, no dot, spaces) without pretending to verify
# that the mailbox exists.
EMAIL_RE = re.compile(
    r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$"
)
# Phone: optional +, digits, spaces, dashes, parentheses; 7-15 digits
# after stripping separators. Only used on numbers actually published
# on a prospect's public page — never generated.
PHONE_RE = re.compile(r"\+?[\d\s().\-]{7,20}")


def normalize_name(name: str) -> str:
    """Canonical form for duplicate matching: lowercase, alphanumerics
    only, single spaces. 'Acme Corp.' and 'acme corp' become identical."""
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def normalize_url(url: str) -> str:
    """Canonical form for URL dedupe: lowercase host, no trailing slash,
    no tracking query params (utm_*, fbclid, gclid, si)."""
    parsed = urlparse(url.strip())
    host = parsed.hostname.lower() if parsed.hostname else ""
    path = parsed.path.rstrip("/") or "/"
    return f"{parsed.scheme}://{host}{path}"


def canonical_handle(url: str) -> str:
    """The identity part of a profile URL, for cross-platform matching:
    e.g. linkedin.com/in/john-smith -> 'linkedin.com/in/john-smith',
    instagram.com/john.smith -> 'instagram.com/john.smith'.

    The FULL path is the handle: using only the first segment would
    collapse every LinkedIn profile to 'linkedin.com/in' (and every
    YouTube channel to 'youtube.com/channel') and wrongly merge
    different people into one prospect.
    """
    parsed = urlparse(url.strip().lower())
    host = parsed.hostname or ""
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path.strip("/")
    return f"{host}/{path}" if path else host


def is_valid_email(email: str) -> bool:
    """Syntax check only. A syntactically valid address found on a
    public page is reported as 'publicly published', never as
    'verified to exist' — this API never sends mail to check."""
    email = email.strip().lower()
    if len(email) > 254 or ".." in email:
        return False
    return bool(EMAIL_RE.match(email))


def extract_emails(text: str) -> list[str]:
    """All syntactically valid emails in *text*, de-duplicated,
    order-preserved. Callers must only pass text from a public page
    belonging to the prospect (never from a search index)."""
    found: list[str] = []
    for match in re.finditer(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text):
        email = match.group(0).lower()
        if is_valid_email(email) and email not in found:
            found.append(email)
    return found


def extract_phones(text: str) -> list[str]:
    """Phone-like numbers in *text*, de-duplicated. Only numbers with
    7-15 digits are kept; short numbers (years, counts) are dropped."""
    found: list[str] = []
    for match in PHONE_RE.finditer(text):
        raw = match.group(0).strip()
        digits = re.sub(r"\D", "", raw)
        if 7 <= len(digits) <= 15 and raw not in found:
            found.append(raw)
    return found


def clean_title(title: str, platform: str) -> str:
    """Turn a search-result title into a prospect name.

    Search titles carry platform suffixes ('| LinkedIn', '- YouTube',
    '(@handle) • Instagram', '... | Facebook'). Strip them, then take
    the leading name part (before ' - ', ' | ', ' – ', ' · ').
    Returns '' when nothing name-like remains.
    """
    text = title.strip()
    # Remove parenthesised handles and trailing platform markers.
    text = re.sub(r"\s*\(@[^)]*\)", "", text)
    for sep in (" | ", " - ", " – ", " — ", " · ", " • ", " :: "):
        if sep in text:
            text = text.split(sep)[0].strip()
    # Drop common junk suffixes that survive the split.
    text = re.sub(
        r"\s+(on|at)\s+(LinkedIn|Instagram|Facebook|X|YouTube|Threads)$",
        "",
        text,
        flags=re.IGNORECASE,
    )
    # A name is 1-6 words, mostly letters. Longer strings are headlines,
    # not names — the caller treats '' as 'not a prospect name'.
    words = text.split()
    if not text or len(words) > 6:
        return ""
    return text
