"""Request/response schemas for POST /prospect-discovery.

Response shape follows spec section 5 exactly for the required fields
(``success``, ``query``, ``total_prospects``, ``prospects`` with
``name`` / ``location`` / ``social_link`` of ``platform`` + ``link``),
plus a ``meta`` object carrying the query understanding, per-platform
status, measured LLM facts and the honest limitations of this run
(spec sections 8 and 11: distinguish verified from inferred, document
platforms that could not be integrated).

Per-prospect extras beyond the spec's example (``relevance_score``,
``evidence`` snippet and ``contact``) are additive only — the spec
fields are always present and first.
"""

from pydantic import BaseModel, field_validator

ALLOWED_PLATFORMS = {
    "Google",
    "LinkedIn",
    "X",
    "YouTube",
    "Instagram",
    "WhatsApp",
    "Facebook",
    "Email",
    "Threads",
}


class ProspectDiscoveryRequest(BaseModel):
    """Body of POST /prospect-discovery: ``{"query": "..."}``."""

    query: str

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        query = value.strip()
        if not query:
            raise ValueError("query must not be empty")
        if len(query) > 500:
            raise ValueError("query must be at most 500 characters")
        return query


class Location(BaseModel):
    city: str = ""
    state: str = ""
    country: str = ""


class QueryUnderstanding(BaseModel):
    """Structured reading of the natural-language query (spec §4.1)."""

    interest: str = ""
    audience: str = ""
    location: Location = Location()
    target_type: str = "individual"  # "individual" | "business"

    @field_validator("target_type")
    @classmethod
    def validate_target_type(cls, value: str) -> str:
        if value not in ("individual", "business"):
            raise ValueError("target_type must be 'individual' or 'business'")
        return value


class SocialLink(BaseModel):
    platform: str
    link: str

    @field_validator("platform")
    @classmethod
    def validate_platform(cls, value: str) -> str:
        if value not in ALLOWED_PLATFORMS:
            raise ValueError(f"unknown platform: {value}")
        return value


class ContactInfo(BaseModel):
    """Publicly published contact details found on the prospect's own
    public pages. Empty lists mean 'not found publicly' — never guessed.
    Email addresses also appear as ``mailto:`` entries in ``social_link``
    (spec §4.4); bare phone numbers live here only, because the spec's
    platform list has no 'Phone' platform."""

    email: list[str] = []
    phone: list[str] = []
    whatsapp: list[str] = []


class Prospect(BaseModel):
    name: str
    location: str = ""
    social_link: list[SocialLink] = []
    # Additive, documented fields (not in the spec's example):
    relevance_score: float = 0.0  # deterministic 0-1 score, see README
    evidence: str = ""  # the search snippet this prospect came from
    contact: ContactInfo = ContactInfo()


class PlatformStatus(BaseModel):
    """What happened per platform in this run. ``status`` is one of:
    ``ok`` (results found), ``no_results``, ``unavailable`` (backend
    error / blocked), ``not_supported`` (no free public search API
    exists and the search index returned nothing usable)."""

    status: str = "no_results"
    results: int = 0
    detail: str = ""


class DiscoveryMeta(BaseModel):
    """Measured run facts, the query understanding, and honest limits."""

    provider: str = ""
    model: str = ""
    latency_ms: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    estimated_cost_usd: float | None = None
    mock: bool = False  # True only when TEST_MODE produced the run
    understanding: QueryUnderstanding = QueryUnderstanding()
    understanding_source: str = "llm"  # "llm" | "deterministic_fallback"
    search_backend: str = ""  # "google_cse" | "bing" | "mock"
    platforms: dict[str, PlatformStatus] = {}
    limitations: list[str] = []
    cache_hit: bool = False


class ProspectDiscoveryResponse(BaseModel):
    success: bool
    query: str
    total_prospects: int
    prospects: list[Prospect] = []
    meta: DiscoveryMeta = DiscoveryMeta()


class ErrorResponse(BaseModel):
    success: bool = False
    query: str = ""
    error: str
