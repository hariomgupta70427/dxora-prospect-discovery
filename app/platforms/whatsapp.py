"""WhatsApp — publicly available contact links.

WhatsApp has no searchable public directory. The only legitimate
discovery is a ``wa.me/<number>`` link published on a prospect's own
public page (business sites commonly link their WhatsApp). This module
therefore never generates a search query of its own — the extractor
collects ``wa.me`` links from fetched public pages.
"""

NAME = "WhatsApp"
DOMAINS = ("wa.me", "api.whatsapp.com")
SEARCH_HINT = ""


def is_profile_url(url: str) -> bool:
    from urllib.parse import urlparse

    path = (urlparse(url).path or "").strip("/")
    return bool(path)  # wa.me/<number> is a contact link
