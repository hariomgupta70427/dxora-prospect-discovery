"""YouTube — public creator and channel profiles.

The authorised API is YouTube Data API v3 (``YOUTUBE_API_KEY``);
without a key, discovery goes through the search index (see README).
Channel URLs (``/@handle``, ``/channel/<id>``, ``/c/<name>``,
``/user/<name>``) are reportable; video, shorts, playlist and search
pages are not — a video is not a prospect record.
"""

NAME = "YouTube"
DOMAINS = ("youtube.com", "youtu.be")
SEARCH_HINT = "YouTube channel"


def is_profile_url(url: str) -> bool:
    from urllib.parse import urlparse

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").rstrip("/")
    if host == "youtu.be":
        return False  # short links are videos, not channels
    if path.startswith(("/@", "/channel/", "/c/", "/user/")):
        return True
    return False
