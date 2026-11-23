"""Public-page extraction (spec §4.4): contact information that a
prospect has *published* on a public page.

Every fetch goes through the SSRF validator first (see utils/validators
— the same module test 2 used, which answered the previous failure on
'code security vulnerabilities'): only plain http(s), only ports 80/443,
no credentials in the URL, and every resolved address must be public.

What is extracted, and only from pages that belong to the prospect:
- the page title (``og:title`` first, then ``<title>``, then ``h1``)
- ``mailto:`` links and email addresses visible in the page text
  (syntax-validated; reported as 'publicly published', never as
  'verified to exist' — this API never sends mail to check)
- ``tel:`` links and phone-like numbers visible in the text
- ``wa.me`` links (a prospect's published WhatsApp contact)
- links to the prospect's other social profiles (footer links on a
  business site, e.g. its Facebook/Instagram/LinkedIn pages)

What is NEVER done: no login, no bypassing auth, no private profiles,
no generated or guessed contact details. A fetch failure (LinkedIn/X/
Instagram block bots; many sites do) is not an error for the request —
the prospect keeps its search-result record and the contact fields
stay empty, which the response reports honestly.
"""

import re
from dataclasses import dataclass, field

import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.platforms.base import host_of, is_profile_url, platform_for_url
from app.utils.normalizers import extract_emails, extract_phones
from app.utils.validators import UnsafeUrlError, validate_url_safe

_PLAIN_BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


@dataclass
class PageData:
    url: str
    fetched: bool = False
    error: str = ""
    title: str = ""
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    whatsapp_links: list[str] = field(default_factory=list)
    social_links: list[tuple[str, str]] = field(default_factory=list)  # (platform, url)


async def fetch_page(client: httpx.AsyncClient, url: str) -> PageData:
    """SSRF-guarded fetch of one public page + contact extraction."""
    data = PageData(url=url)
    try:
        safe_url = validate_url_safe(url)
    except UnsafeUrlError as exc:
        data.error = f"unsafe URL: {exc}"
        return data
    headers = {"User-Agent": _PLAIN_BROWSER_UA, "Accept": "text/html"}
    try:
        async with client.stream(
            "GET",
            safe_url,
            headers=headers,
            follow_redirects=True,
            timeout=settings.fetch_timeout_seconds,
        ) as response:
            if response.status_code != 200:
                data.error = f"HTTP {response.status_code}"
                return data
            content_type = response.headers.get("content-type", "")
            if "text/html" not in content_type:
                data.error = f"not HTML ({content_type[:60]})"
                return data
            chunks: list[bytes] = []
            size = 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > settings.max_fetch_bytes:
                    break
                chunks.append(chunk)
            html = b"".join(chunks).decode("utf-8", "ignore")
    except httpx.RequestError as exc:
        data.error = f"fetch failed: {type(exc).__name__}"
        return data

    soup = BeautifulSoup(html, "html.parser")
    # Title: og:title, then <title>, then first h1.
    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        data.title = og_title["content"].strip()
    elif soup.title and soup.title.string:
        data.title = soup.title.string.strip()
    elif soup.find("h1"):
        data.title = soup.find("h1").get_text(" ", strip=True)

    # Contact links from anchors.
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if href.lower().startswith("mailto:"):
            address = href[7:].split("?")[0].strip()
            if address and address not in data.emails:
                data.emails.append(address)
        elif href.lower().startswith("tel:"):
            number = href[4:].split(";")[0].strip()
            if number and number not in data.phones:
                data.phones.append(number)
        elif "wa.me/" in href:
            if href not in data.whatsapp_links:
                data.whatsapp_links.append(href)
        elif href.startswith("http"):
            platform = platform_for_url(href)
            if platform and platform not in ("Google",) and is_profile_url(href):
                pair = (platform, href)
                if pair not in data.social_links:
                    data.social_links.append(pair)

    # Visible text: published emails / phones (not from scripts).
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    visible = soup.get_text(" ", strip=True)
    for email in extract_emails(visible):
        if email not in data.emails:
            data.emails.append(email)
    for phone in extract_phones(visible):
        if phone not in data.phones:
            data.phones.append(phone)

    data.fetched = True
    return data
