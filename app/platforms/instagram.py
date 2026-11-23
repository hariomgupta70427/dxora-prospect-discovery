"""Instagram — public profiles.

No free public search API exists; discovery goes through the search
index (see README). ``/<handle>`` is a profile; ``/p/`` (posts),
``/reel/``, explore and login pages are not.
"""

NAME = "Instagram"
DOMAINS = ("instagram.com",)
SEARCH_HINT = "instagram.com"

_BLOCKED_SEGMENTS = ("/p/", "/reel/", "/reels/", "/explore", "/accounts", "/direct")


def is_profile_url(url: str) -> bool:
    from urllib.parse import urlparse

    path = (urlparse(url).path or "").lower().rstrip("/")
    if not path or path == "/":
        return False
    if any(path.startswith(seg) for seg in _BLOCKED_SEGMENTS):
        return False
    return len(path.strip("/").split("/")) == 1
