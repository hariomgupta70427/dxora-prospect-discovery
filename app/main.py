"""AI-Powered Multi-Platform Prospect Discovery API — FastAPI app.

One endpoint: POST /prospect-discovery with ``{"query": "..."}``.
Flow: understand the query (LLM, deterministic fallback) -> search
across the 9 platforms (Google CSE when configured, else Bing public
web search; YouTube Data API when configured) -> attribute, score
and deduplicate prospects -> fetch top business pages for publicly
published contact details -> structured JSON (spec §5).
Interactive docs at /docs.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import settings
from app.schemas import ErrorResponse, ProspectDiscoveryRequest, ProspectDiscoveryResponse
from app.services import prospect_service

app = FastAPI(
    title="AI-Powered Multi-Platform Prospect Discovery API",
    description=(
        "Discover real public prospect profiles across 9 platforms "
        "(Google, LinkedIn, X, YouTube, Instagram, WhatsApp, Facebook, "
        "Email, Threads) from a natural-language query. Only verified "
        "public links are returned — nothing is fabricated. "
        "Primary LLM: NVIDIA Nemotron 3 Ultra; fallback: Gemini 2.5 Flash."
    ),
    version="1.0.0",
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return the same error envelope for body-validation failures
    (FastAPI's default 422 body has a different shape)."""
    detail = "; ".join(str(e.get("msg", "")) for e in exc.errors()) or "invalid request"
    return JSONResponse(
        status_code=422,
        content=ErrorResponse(query="", error=detail).model_dump(),
    )


@app.get("/", summary="Service info")
async def root() -> dict:
    return {
        "service": "AI-Powered Multi-Platform Prospect Discovery API",
        "version": "1.0.0",
        "endpoint": "POST /prospect-discovery",
        "docs": "/docs",
        "llm_configured": settings.llm_configured,
        "search_backend": (
            "google_cse" if settings.google_cse_configured else "bing"
        ),
        "test_mode": settings.test_mode,
    }


@app.get("/health", summary="Health check")
async def health() -> dict:
    return {"status": "ok"}


@app.post(
    "/prospect-discovery",
    response_model=ProspectDiscoveryResponse,
    summary="Discover prospects across platforms",
    responses={
        422: {"model": ErrorResponse, "description": "Invalid query"},
        502: {"model": ErrorResponse, "description": "Discovery failed"},
    },
)
async def prospect_discovery(
    payload: ProspectDiscoveryRequest,
) -> ProspectDiscoveryResponse | JSONResponse:
    """Understand the query, discover, score and consolidate prospects.

    422 — empty or over-long query.
    502 — every search backend failed AND no usable understanding
    could be produced (a partial failure still returns 200 with the
    platforms that did work, per spec §11).
    """
    try:
        return await prospect_service.discover(payload.query)
    except Exception as exc:  # pragma: no cover - safety net
        return JSONResponse(
            status_code=502,
            content=ErrorResponse(
                query=payload.query, error=f"discovery failed: {exc}"
            ).model_dump(),
        )
