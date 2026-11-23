"""LinkedIn — public professional profiles.

There is no free public search API for LinkedIn: profile discovery
goes through the search index (see README). ``/in/<slug>`` is a
person, ``/company/<slug>`` is a company page; both are reportable.
Login, jobs, feed and search pages are not.
"""

NAME = "LinkedIn"
DOMAINS = ("linkedin.com",)
SEARCH_HINT = "linkedin.com"

_BLOCKED_SEGMENTS = ("/login", "/jobs", "/feed", "/search", "/messaging", "/checkpoint")


def is_profile_url(url: str) -> bool:
    from urllib.parse import urlparse

    path = (urlparse(url).path or "").lower().rstrip("/")
    if any(path.startswith(seg) for seg in _BLOCKED_SEGMENTS):
        return False
    return path.startswith(("/in/", "/company/", "/school/"))
