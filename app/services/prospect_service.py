"""Orchestration for POST /prospect-discovery (spec §7 flow).

1. Understand the query (LLM, deterministic fallback).
2. Search — one general query, one website query (business targets),
   and one site-scoped query per social platform, run concurrently.
   YouTube uses the Data API v3 when YOUTUBE_API_KEY is set.
3. Attribute every result to a platform by its domain, validate the
   URL (SSRF), drop listicles/generic titles, score relevance
   deterministically, keep >= MIN_RELEVANCE_SCORE.
4. Fetch the top website candidates (SSRF-guarded) for publicly
   published contact details and extra social links.
5. Deduplicate/consolidate, cap, and return the spec §5 shape plus a
   meta object with the understanding, per-platform status, measured
   LLM facts and honest limitations.

Failures are per-platform, never whole-request: a platform whose
search fails is reported ``unavailable`` and the rest still return.
Only a total failure (no LLM understanding AND no search backend
responding) becomes a 502 — see main.py.
"""

import asyncio
import time

import httpx

from app.config import settings
from app.platforms import base as platforms
from app.schemas import (
    ContactInfo,
    DiscoveryMeta,
    PlatformStatus,
    Prospect,
    ProspectDiscoveryResponse,
    QueryUnderstanding,
    SocialLink,
)
from app.services import search_service
from app.services.deduplication_service import deduplicate
from app.services.profile_extractor import fetch_page
from app.services.query_service import understand_query
from app.services.relevance_service import score_candidate
from app.utils.normalizers import clean_title

# In-memory cache: normalized query -> (response, timestamp).
_CACHE: dict[str, tuple[ProspectDiscoveryResponse, float]] = {}

_STATIC_LIMITATIONS = [
    "LinkedIn, X, Instagram, Threads and Facebook have no free public "
    "search API; discovery for them goes through the public web search "
    "index, which returns only publicly indexed profiles.",
    "WhatsApp has no searchable directory; only wa.me links published "
    "on a prospect's public page are reported.",
    "Email addresses are publicly published ones only, syntax-validated, "
    "never verified by sending mail; nothing is generated or guessed.",
]

_LISTICLE_MARKERS = ("best ", "top 10", "top-10", "list of", "directory", "near me")


def _location_string(understanding: QueryUnderstanding) -> str:
    loc = understanding.location
    parts = [p for p in (loc.city, loc.state, loc.country) if p]
    return ", ".join(parts)


def _build_search_queries(understanding: QueryUnderstanding) -> list[tuple[str, str]]:
    """(platform_name, query_text) pairs. 'general' and 'website' are
    pseudo-platforms whose results are attributed by domain.

    The platform hint is a domain (``linkedin.com``) and goes FIRST:
    Bing ignores ``site:`` operators and trailing platform words, but
    a leading domain measurably biases its results toward that domain
    (verified live 24 Nov 2026). The general query uses audience +
    place only — repeating the interest (``Football Football
    lovers ...``) adds nothing.
    """
    loc = understanding.location
    place = " ".join(p for p in (loc.city, loc.country) if p)
    interest = understanding.interest
    audience = understanding.audience
    queries: list[tuple[str, str]] = [
        ("general", " ".join(p for p in (audience, place) if p)),
    ]
    if understanding.target_type == "business":
        queries.append(("website", " ".join(p for p in (interest, place) if p)))
    for name in ("LinkedIn", "YouTube", "Instagram", "Facebook", "X", "Threads"):
        hint = platforms.search_hint(name)
        queries.append(
            (name, " ".join(p for p in (hint, audience, place) if p))
        )
    return [(name, q) for name, q in queries if q.strip()]


def _estimate_cost_usd(provider: str, usage: dict | None) -> float | None:
    """Measured-token cost. NVIDIA's hosted free tier is $0.00; Gemini
    2.5 Flash is $0.30 / $2.50 per 1M input/output tokens (prices as
    listed in the README, checked 24 Nov 2026)."""
    if not usage:
        return None
    if provider == "NVIDIA":
        return 0.0
    if provider == "Gemini":
        prompt = usage.get("prompt_tokens") or 0
        completion = usage.get("completion_tokens") or 0
        return round(prompt / 1_000_000 * 0.30 + completion / 1_000_000 * 2.50, 6)
    return None


async def _search_one(
    sem: asyncio.Semaphore, platform: str, query: str
) -> tuple[str, list, str, str]:
    """Run one platform search. Returns (platform, results, backend, error)."""
    async with sem:
        await asyncio.sleep(0.15)  # stagger: don't hammer the backend
        try:
            if platform == "YouTube" and settings.youtube_api_key:
                results = await search_service.search_youtube_api(query)
                return platform, results, "youtube_api", ""
            results, backend = await search_service.search(query)
            return platform, results, backend, ""
        except search_service.SearchError as exc:
            return platform, [], "", str(exc)


async def discover(query: str) -> ProspectDiscoveryResponse:
    """Run the full discovery pipeline for one query."""
    cache_key = " ".join(query.lower().split())
    cached = _CACHE.get(cache_key)
    if cached and time.monotonic() - cached[1] < settings.cache_ttl_seconds:
        response, _ = cached
        response.meta.cache_hit = True
        return response

    started = time.monotonic()
    understanding, llm_meta, llm_usage, llm_latency, source = await understand_query(query)
    location_str = _location_string(understanding)

    search_queries = _build_search_queries(understanding)
    sem = asyncio.Semaphore(3)
    try:
        search_results = await asyncio.wait_for(
            asyncio.gather(
                *[_search_one(sem, name, q) for name, q in search_queries]
            ),
            timeout=settings.search_phase_timeout_seconds,
        )
    except asyncio.TimeoutError:
        # A slow backend must not stall the request: report every
        # platform as timed out and still return a response.
        search_results = [
            (name, [], "", "search phase timed out")
            for name, _ in search_queries
        ]

    # Attribute results to platforms and score them.
    platform_status: dict[str, PlatformStatus] = {}
    backend_used = "mock" if settings.test_mode else ""
    candidates: list[Prospect] = []
    for platform, results, backend, error in search_results:
        if backend:
            backend_used = backend
        if error:
            platform_status[platform] = PlatformStatus(
                status="unavailable", results=0, detail=error[:200]
            )
            continue
        kept = 0
        for result in results:
            prospect = _result_to_prospect(result, understanding, location_str)
            if prospect is not None:
                candidates.append(prospect)
                kept += 1
        platform_status[platform] = PlatformStatus(
            status="ok" if kept else "no_results",
            results=kept,
            detail="" if kept else "search returned no usable profiles",
        )

    # Re-attribute: a result found by the 'general'/'website' query
    # belongs to the platform of its own domain (done in
    # _result_to_prospect); merge those counts into platform_status.
    _fold_general_counts(candidates, platform_status)

    # Fetch top website candidates for contact details.
    candidates.sort(key=lambda p: p.relevance_score, reverse=True)
    await _enrich_with_contacts(candidates)

    prospects = deduplicate(candidates)[: settings.max_prospects]
    prospects.sort(key=lambda p: p.relevance_score, reverse=True)

    limitations = list(_STATIC_LIMITATIONS)
    if not settings.google_cse_configured:
        limitations.append(
            "No search API key is configured — discovery uses the Bing "
            "public web search page. Set GOOGLE_API_KEY + GOOGLE_CX for "
            "the official Google Custom Search JSON API (free tier: 100 "
            "queries/day)."
        )
    if not settings.youtube_api_key:
        limitations.append(
            "YouTube Data API v3 is not configured (YOUTUBE_API_KEY); "
            "YouTube discovery goes through the search index."
        )
    for name, status in platform_status.items():
        if status.status == "unavailable":
            limitations.append(
                f"{name} search was unavailable in this run ({status.detail})."
            )

    meta = DiscoveryMeta(
        provider=llm_meta.get("provider", ""),
        model=llm_meta.get("model", ""),
        latency_ms=int(llm_latency),
        prompt_tokens=(llm_usage or {}).get("prompt_tokens"),
        completion_tokens=(llm_usage or {}).get("completion_tokens"),
        estimated_cost_usd=_estimate_cost_usd(
            llm_meta.get("provider", ""), llm_usage
        ),
        mock=bool(llm_meta.get("mock", False)),
        understanding=understanding,
        understanding_source=source,
        search_backend=backend_used or "bing",
        platforms=platform_status,
        limitations=limitations,
        cache_hit=False,
    )
    response = ProspectDiscoveryResponse(
        success=True,
        query=query,
        total_prospects=len(prospects),
        prospects=prospects,
        meta=meta,
    )
    _CACHE[cache_key] = (response, time.monotonic())
    return response


def _result_to_prospect(result, understanding, location_str) -> Prospect | None:
    """Turn one search result into a scored Prospect, or None when it
    is not a reportable profile (login page, listicle, generic title,
    or below the relevance cutoff)."""
    url = result.url
    platform = platforms.platform_for_url(url) or "Google"
    if not platforms.is_profile_url(url):
        return None
    title = result.title.strip()
    if not title:
        return None
    lowered = title.lower()
    if any(marker in lowered for marker in _LISTICLE_MARKERS):
        return None
    name = clean_title(title, platform)
    if not name:
        return None
    score = score_candidate(title, result.snippet, understanding)
    if score < settings.min_relevance_score:
        return None
    return Prospect(
        name=name,
        location=location_str,
        social_link=[SocialLink(platform=platform, link=url)],
        relevance_score=score,
        evidence=result.snippet[:300],
    )


def _fold_general_counts(
    candidates: list[Prospect], platform_status: dict[str, PlatformStatus]
) -> None:
    """Count attributed prospects per platform (from the general /
    website searches) and fill in status for platforms that had no
    dedicated query results."""
    counts: dict[str, int] = {}
    for prospect in candidates:
        for link in prospect.social_link:
            counts[link.platform] = counts.get(link.platform, 0) + 1
    for name, count in counts.items():
        status = platform_status.get(name)
        if status is None:
            platform_status[name] = PlatformStatus(status="ok", results=count)
        elif status.status == "no_results" and count > 0:
            status.status = "ok"
            status.results = count
            status.detail = ""  # the earlier 'no usable profiles' note no longer applies


async def _enrich_with_contacts(candidates: list[Prospect]) -> None:
    """Fetch the top website (Google-platform) candidates for publicly
    published contact details and extra social links. Platform profile
    pages are NOT fetched — they block bots and the search result is
    already the record."""
    websites = [
        p
        for p in candidates
        if any(link.platform == "Google" for link in p.social_link)
    ][: settings.max_pages_to_fetch]
    if not websites:
        return
    headers = {"User-Agent": "Mozilla/5.0"}
    async with httpx.AsyncClient(
        headers=headers,
        follow_redirects=True,
        timeout=settings.fetch_timeout_seconds,
    ) as client:
        pages = await asyncio.gather(
            *[
                fetch_page(client, next(l.link for l in p.social_link if l.platform == "Google"))
                for p in websites
            ]
        )
    for prospect, page in zip(websites, pages):
        if not page.fetched:
            continue
        for email in page.emails:
            if email not in prospect.contact.email:
                prospect.contact.email.append(email)
                link = SocialLink(platform="Email", link=f"mailto:{email}")
                if link not in prospect.social_link:
                    prospect.social_link.append(link)
        for phone in page.phones:
            if phone not in prospect.contact.phone:
                prospect.contact.phone.append(phone)
        for wa in page.whatsapp_links:
            if wa not in prospect.contact.whatsapp:
                prospect.contact.whatsapp.append(wa)
                link = SocialLink(platform="WhatsApp", link=wa)
                if link not in prospect.social_link:
                    prospect.social_link.append(link)
        for platform_name, link_url in page.social_links:
            link = SocialLink(platform=platform_name, link=link_url)
            if link not in prospect.social_link:
                prospect.social_link.append(link)
        # A better name from the page title (business sites often have
        # cleaner titles than the search snippet).
        if page.title:
            from app.utils.normalizers import clean_title as _clean

            better = _clean(page.title, "Google")
            if better and len(better.split()) <= 6:
                prospect.name = better
