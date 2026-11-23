"""X (Twitter) — public user profiles.

No free public search API exists; discovery goes through the search
index (see README). ``/<handle>`` is a profile; home, search, explore
and settings pages are not.
"""

NAME = "X"
DOMAINS = ("x.com", "twitter.com")
SEARCH_HINT = "X Twitter"

_BLOCKED_SEGMENTS = ("/home", "/search", "/explore", "/settings", "/login", "/i/")


def is_profile_url(url: str) -> bool:
    from urllib.parse import urlparse

    path = (urlparse(url).path or "").lower().rstrip("/")
    if not path or path == "/":
        return False
    if any(path.startswith(seg) for seg in _BLOCKED_SEGMENTS):
        return False
    # A profile is a single path segment (the handle).
    return len(path.strip("/").split("/")) == 1
