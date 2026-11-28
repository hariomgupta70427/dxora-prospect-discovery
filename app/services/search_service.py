"""Search service: the discovery source (spec §3, §7).

Two backends, one result shape — ``SearchResult(title, url, snippet,
source)``:

1. **Google Custom Search JSON API** (``google_cse``) — used when
   ``GOOGLE_API_KEY`` and ``GOOGLE_CX`` are both set. This is the
   official, authorised search API and the recommended production
   setup (free tier: 100 queries/day). Results arrive as clean JSON
   with real destination URLs.
2. **Bing public web search** (``bing``) — used when no search API
   key is configured. No key is required; result links are wrapped in
   Bing ``/ck/a`` redirect links, whose ``u`` query parameter is the
   base64url-encoded destination URL — decoded locally, no extra
   request. When the ``u`` parameter is absent, the link is resolved
   by following it once (streamed, body discarded).

Honest limits, documented in the README too: Bing is a public web
page, not an API — it can rate-limit or change markup. Every call
retries once after a short pause, and a backend failure never fails
the whole request: the platform is reported ``unavailable`` and the
other platforms' results are still returned (spec §11: handle
platform API limitations gracefully).

DuckDuckGo and Mojeek were tested on 24 Nov 2026 and both block
automated queries from this environment (DDG serves a bot challenge,
Mojeek returns 403) — they are NOT used.
"""

import asyncio
import base64
import re
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup

from app.config import settings

BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

_GOOGLE_CSE_URL = "https://www.googleapis.com/customsearch/v1"
_BING_URL = "https://www.bing.com/search"


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str = ""
    source: str = "bing"  # "google_cse" | "bing"


class SearchError(Exception):
    """The search backend failed (after its retry)."""


def _decode_bing_destination(href: str) -> str | None:
    """Bing wraps result links as ``/ck/a?...&u=a1<base64url>`` where
    ``u`` is the destination URL, base64url-encoded with an ``a1``
    version prefix. Decode it locally; return None when absent."""
    match = re.search(r"[?&]u=a1([A-Za-z0-9_\-]+)", href)
    if not match:
        return None
    token = match.group(1)
    token += "=" * (-len(token) % 4)
    try:
        return base64.urlsafe_b64decode(token).decode("utf-8", "ignore")
    except (ValueError, UnicodeDecodeError):
        return None


async def _resolve_bing_link(client: httpx.AsyncClient, href: str) -> str | None:
    """Resolve a Bing ``/ck/a`` link to its real destination.

    First try the ``u`` parameter (free, no request). Otherwise follow
    the link once, streamed so the destination page body is never
    downloaded, and decode ``u`` from the final URL.
    """
    decoded = _decode_bing_destination(href)
    if decoded:
        return decoded
    try:
        async with client.stream(
            "GET", href, follow_redirects=True, timeout=10.0
        ) as response:
            final = str(response.url)
            return _decode_bing_destination(final) or (
                final if "bing.com" not in final else None
            )
    except httpx.RequestError:
        return None


def _parse_bing_html(html: str) -> list[tuple[str, str, str]]:
    """Extract (title, href, snippet) from a Bing results page.
    Returns raw hrefs — callers resolve them with _resolve_bing_link."""
    soup = BeautifulSoup(html, "html.parser")
    out: list[tuple[str, str, str]] = []
    for item in soup.select("li.b_algo"):
        anchor = item.select_one("h2 a")
        if not anchor or not anchor.get("href"):
            continue
        caption = item.select_one(".b_caption p") or item.select_one(".b_caption")
        snippet = caption.get_text(" ", strip=True) if caption else ""
        out.append(
            (anchor.get_text(" ", strip=True), anchor["href"], snippet)
        )
    return out


async def _search_bing(
    client: httpx.AsyncClient, query: str, count: int
) -> list[SearchResult]:
    """One Bing search with a single retry. Returns raw results with
    resolved destination URLs (unresolvable links are dropped)."""
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            response = await client.get(
                _BING_URL,
                params={"q": query, "count": count},
                timeout=settings.search_timeout_seconds,
            )
            if response.status_code != 200:
                raise SearchError(f"Bing returned HTTP {response.status_code}")
            raw = _parse_bing_html(response.text)
            # Resolve destination links concurrently: resolving them
            # one by one costs up to 10 s per link (8 links = 80 s
            # per search), which is what let one slow backend stall
            # a whole request. Concurrently the whole batch is
            # bounded by a single 10 s timeout.
            urls = await asyncio.gather(
                *[_resolve_bing_link(client, href) for _, href, _ in raw[:count]]
            )
            results: list[SearchResult] = []
            for (title, _href, snippet), url in zip(raw[:count], urls):
                if url:
                    results.append(SearchResult(title=title, url=url, snippet=snippet))
            if not results:
                # Bing intermittently serves an empty/challenge page
                # with HTTP 200 — treat as retryable, not as a real
                # empty result set.
                raise SearchError("Bing returned no results (empty page)")
            return results
        except (httpx.RequestError, SearchError) as exc:
            last_error = exc
            await asyncio.sleep(1.5)
    raise SearchError(f"Bing search failed after retry: {last_error}")


async def _search_google_cse(
    client: httpx.AsyncClient, query: str, count: int
) -> list[SearchResult]:
    """Google Custom Search JSON API. ``num`` is capped at 10 by the API."""
    try:
        response = await client.get(
            _GOOGLE_CSE_URL,
            params={
                "key": settings.google_api_key,
                "cx": settings.google_cx,
                "q": query,
                "num": min(count, 10),
            },
            timeout=settings.search_timeout_seconds,
        )
    except httpx.RequestError as exc:
        raise SearchError(f"Google CSE request failed: {exc}") from exc
    if response.status_code != 200:
        raise SearchError(
            f"Google CSE returned HTTP {response.status_code}: "
            f"{response.text[:200]}"
        )
    results: list[SearchResult] = []
    for item in response.json().get("items", [])[:count]:
        link = item.get("link", "")
        if link:
            results.append(
                SearchResult(
                    title=item.get("title", ""),
                    url=link,
                    snippet=item.get("snippet", ""),
                    source="google_cse",
                )
            )
    return results


async def search_youtube_api(query: str, count: int = 8) -> list[SearchResult]:
    """YouTube Data API v3 channel search — the authorised YouTube
    source. Requires YOUTUBE_API_KEY (free tier quota). Returns
    channel records as SearchResults with source 'youtube_api'."""
    try:
        async with httpx.AsyncClient(timeout=settings.search_timeout_seconds) as client:
            response = await client.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "key": settings.youtube_api_key,
                    "q": query,
                    "type": "channel",
                    "part": "snippet",
                    "maxResults": min(count, 10),
                },
            )
    except httpx.RequestError as exc:
        raise SearchError(f"YouTube API request failed: {exc}") from exc
    if response.status_code != 200:
        raise SearchError(
            f"YouTube API returned HTTP {response.status_code}: "
            f"{response.text[:200]}"
        )
    results: list[SearchResult] = []
    for item in response.json().get("items", [])[:count]:
        channel_id = item.get("id", {}).get("channelId", "")
        snippet = item.get("snippet", {})
        if channel_id:
            results.append(
                SearchResult(
                    title=snippet.get("channelTitle", ""),
                    url=f"https://www.youtube.com/channel/{channel_id}",
                    snippet=snippet.get("description", "")[:300],
                    source="youtube_api",
                )
            )
    return results


async def search(
    query: str, count: int | None = None
) -> tuple[list[SearchResult], str]:
    """Run one search. Returns (results, backend_name).

    Backend choice: Google CSE when configured, else Bing. In
    TEST_MODE returns no results (unit tests inject their own).
    """
    if settings.test_mode:
        return [], "mock"
    count = count or settings.search_results_per_query
    headers = {"User-Agent": BROWSER_UA}
    async with httpx.AsyncClient(
        headers=headers,
        follow_redirects=True,
        timeout=settings.search_timeout_seconds,
    ) as client:
        if settings.google_cse_configured:
            return await _search_google_cse(client, query, count), "google_cse"
        return await _search_bing(client, query, count), "bing"
