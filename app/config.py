"""Configuration for the AI-Powered Multi-Platform Prospect Discovery API.

All credentials come from environment variables only. Nothing secret is
hardcoded or committed. Copy ``.env.example`` to ``.env`` and fill it in.

Discovery sources (in order of preference):
1. Google Custom Search JSON API — used when GOOGLE_API_KEY and
   GOOGLE_CX are both set. This is the authorised, official search API
   and the recommended production setup (free tier: 100 queries/day).
2. Bing public web search — no key required. Used as the discovery
   source when no search API key is configured. Result links are
   resolved to their real destination URLs (Bing wraps them in
   ``/ck/a`` redirect links whose ``u`` parameter is the base64url
   destination). See README for the honest limitations of this path.
3. YouTube Data API v3 — used for YouTube channel search when
   YOUTUBE_API_KEY is set; otherwise YouTube discovery goes through
   the search backend above with a site-scoped query.
"""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

# Load .env at import time so `uvicorn app.main:app` picks up keys
# without the shell having to export them. python-dotenv never prints
# values; a missing .env is fine (keys can come from real env vars).
load_dotenv()


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _sanitize_no_proxy() -> None:
    """httpx 0.28.1 raises ``InvalidURL: Invalid port: ':1]'`` when
    constructing any client if ``no_proxy``/``NO_PROXY`` contains a
    bracketed IPv6 literal such as ``[::1]`` — which is exactly what
    some sandboxes put in the default NO_PROXY. Strip bracketed entries
    at import time (before any httpx client is built); ``localhost``
    and ``127.0.0.1`` stay bypassed. Harmless anywhere else."""
    for var in ("no_proxy", "NO_PROXY"):
        value = os.environ.get(var)
        if not value:
            continue
        os.environ[var] = ",".join(e for e in value.split(",") if "[" not in e)


_sanitize_no_proxy()


@dataclass
class Settings:
    """All settings, read from the environment at import time."""

    # Test mode: when "1", the LLM service returns a deterministic mock
    # understanding and the search service returns no live results —
    # no LLM call, no key, no network — for the unit test suite.
    # Live smoke tests run with TEST_MODE unset.
    test_mode: bool = field(default_factory=lambda: _env("TEST_MODE") == "1")

    # Primary LLM: NVIDIA hosted API (OpenAI-compatible chat completions).
    # Free prototyping tier key from https://build.nvidia.com.
    nvidia_api_key: str = field(default_factory=lambda: _env("NVIDIA_API_KEY"))
    nvidia_base_url: str = field(
        default_factory=lambda: _env(
            "NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1/chat/completions"
        )
    )
    nvidia_model: str = field(
        default_factory=lambda: _env("NVIDIA_MODEL", "nvidia/nemotron-3-ultra-550b-a55b")
    )

    # Fallback LLM: Google Gemini free tier (only used when set and the
    # primary call fails).
    gemini_api_key: str = field(default_factory=lambda: _env("GEMINI_API_KEY"))
    gemini_model: str = field(
        default_factory=lambda: _env("GEMINI_MODEL", "gemini-2.5-flash")
    )

    # Optional authorised search APIs (see module docstring). When
    # unset, the public Bing web search backend is used instead.
    google_api_key: str = field(default_factory=lambda: _env("GOOGLE_API_KEY"))
    google_cx: str = field(default_factory=lambda: _env("GOOGLE_CX"))
    youtube_api_key: str = field(default_factory=lambda: _env("YOUTUBE_API_KEY"))

    # Fetching / discovery limits.
    search_timeout_seconds: float = 20.0
    fetch_timeout_seconds: float = 10.0
    # Overall deadline for the whole search phase (all platforms
    # together). A single slow backend must not stall the request
    # past this: on timeout the platforms report "search phase
    # timed out" and the endpoint still returns a response.
    search_phase_timeout_seconds: float = 120.0
    max_redirects: int = 5
    max_fetch_bytes: int = 500_000
    # How many search results to keep per search query.
    search_results_per_query: int = 8
    # How many candidate pages to fetch for contact extraction.
    max_pages_to_fetch: int = 8
    # Minimum deterministic relevance score (0-1) for a prospect to be
    # returned. Documented in the README.
    min_relevance_score: float = 0.30
    # Maximum prospects returned per request.
    max_prospects: int = 10
    # In-memory cache TTL for query understanding + search results.
    cache_ttl_seconds: int = 600

    @property
    def llm_configured(self) -> bool:
        return bool(self.nvidia_api_key or self.gemini_api_key)

    @property
    def google_cse_configured(self) -> bool:
        return bool(self.google_api_key and self.google_cx)


settings = Settings()
