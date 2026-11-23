"""Threads — public profiles.

No free public search API exists; discovery goes through the search
index (see README). ``/@handle`` is a profile; everything else
(login, search, post pages) is not.
"""

NAME = "Threads"
DOMAINS = ("threads.net", "threads.com")
SEARCH_HINT = "threads.net"


def is_profile_url(url: str) -> bool:
    from urllib.parse import urlparse

    path = (urlparse(url).path or "").lower().rstrip("/")
    return path.startswith("/@") and len(path.strip("/").split("/")) == 1
