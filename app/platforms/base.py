"""Platform registry: which domains belong to which platform, and
whether a URL is a profile/page URL worth reporting (as opposed to a
login wall, a search page, or a help page).

The spec's platform names are used verbatim (spec §5 output rule 5).
A prospect's official website is reported under platform ``Google``:
spec §3 defines Google's discovery target as 'publicly indexed
profiles and websites', so the website is the Google-platform record
for a business prospect.
"""

from urllib.parse import urlparse

from app.platforms import (
    email,
    facebook,
    google,
    instagram,
    linkedin,
    threads,
    whatsapp,
    x_platform,
    youtube,
)

# Every platform module in one place, in spec order.
PLATFORMS = [
    google,
    linkedin,
    x_platform,
    youtube,
    instagram,
    whatsapp,
    facebook,
    email,
    threads,
]

# domain (no www.) -> platform module
DOMAIN_MAP: dict[str, object] = {}
for _mod in PLATFORMS:
    for _domain in _mod.DOMAINS:
        DOMAIN_MAP[_domain] = _mod


def host_of(url: str) -> str:
    """Lowercase host without a leading www."""
    try:
        host = urlparse(url).hostname or ""
    except ValueError:
        return ""
    host = host.lower()
    return host[4:] if host.startswith("www.") else host


def platform_for_url(url: str) -> str | None:
    """The spec platform name for *url*, or None when the URL belongs
    to no listed platform. Subdomains count (e.g. m.facebook.com)."""
    host = host_of(url)
    if not host:
        return None
    module = DOMAIN_MAP.get(host)
    if module is not None:
        return module.NAME
    for domain, module in DOMAIN_MAP.items():
        if host.endswith("." + domain):
            return module.NAME
    return None


def is_profile_url(url: str) -> bool:
    """True when *url* looks like a public profile/page, not a login,
    search, help or settings page. Platform modules define their own
    path rules; unknown hosts are treated as business websites (a
    prospect's own site is a valid Google-platform record)."""
    host = host_of(url)
    if not host:
        return False
    module = DOMAIN_MAP.get(host)
    if module is None:
        for domain, mod in DOMAIN_MAP.items():
            if host.endswith("." + domain):
                module = mod
                break
    if module is None:
        # A non-platform host: the prospect's own website. It is a
        # reportable record unless it is obviously a search/list page.
        path = (urlparse(url).path or "").lower()
        return not any(
            seg in path
            for seg in ("/search", "/login", "/signup", "/register", "/cart", "/checkout")
        )
    return module.is_profile_url(url)


def search_hint(platform_name: str) -> str:
    """Extra words added to the search query for a platform, so the
    index returns that platform's pages (the backend may ignore
    ``site:`` operators, so plain words are the reliable signal)."""
    for mod in PLATFORMS:
        if mod.NAME == platform_name:
            return mod.SEARCH_HINT
    return ""
