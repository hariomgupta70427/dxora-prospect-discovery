"""Facebook — public profiles and pages.

No free public search API exists; discovery goes through the search
index (see README). Profile/page URLs are reportable; login, groups,
marketplace, watch and search pages are not.
"""

NAME = "Facebook"
DOMAINS = ("facebook.com", "fb.com")
SEARCH_HINT = "facebook.com"

_BLOCKED_SEGMENTS = (
    "/login", "/groups", "/marketplace", "/watch", "/search",
    "/settings", "/events", "/gaming",
)


def is_profile_url(url: str) -> bool:
    from urllib.parse import urlparse

    path = (urlparse(url).path or "").lower().rstrip("/")
    if not path or path == "/":
        return False
    if any(path.startswith(seg) for seg in _BLOCKED_SEGMENTS):
        return False
    return len(path.strip("/").split("/")) <= 2
