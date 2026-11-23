"""Tests for the Prospect Discovery API.

Unit tests run with TEST_MODE=1 (mock LLM, no live search, no keys).
Live behaviour is covered by the smoke test script (see
live-smoke-test.log), not by this suite.
"""

import os

os.environ["TEST_MODE"] = "1"

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.platforms import base as platforms
from app.schemas import Prospect, ProspectDiscoveryRequest, SocialLink
from app.services import prospect_service, search_service
from app.services.deduplication_service import deduplicate
from app.services.query_service import parse_query_deterministic
from app.services.relevance_service import score_candidate
from app.schemas import QueryUnderstanding, Location
from app.utils.normalizers import (
    clean_title,
    extract_emails,
    is_valid_email,
    normalize_name,
    normalize_url,
)
from app.utils.validators import UnsafeUrlError, validate_url_safe

client = TestClient(app)


# --- validators / SSRF -------------------------------------------------

def test_validate_url_safe_accepts_public_https():
    assert validate_url_safe("https://www.linkedin.com/in/john-smith") == (
        "https://www.linkedin.com/in/john-smith"
    )


def test_validate_url_safe_rejects_schemes():
    with pytest.raises(UnsafeUrlError):
        validate_url_safe("file:///etc/passwd")
    with pytest.raises(UnsafeUrlError):
        validate_url_safe("ftp://example.com/x")


def test_validate_url_safe_rejects_localhost_and_private():
    with pytest.raises(UnsafeUrlError):
        validate_url_safe("http://localhost:4000/admin")
    with pytest.raises(UnsafeUrlError):
        validate_url_safe("http://192.168.1.10/internal")
    with pytest.raises(UnsafeUrlError):
        validate_url_safe("http://10.0.0.5/")
    with pytest.raises(UnsafeUrlError):
        validate_url_safe("http://127.0.0.1:8000/")


def test_validate_url_safe_rejects_credentials_and_ports():
    with pytest.raises(UnsafeUrlError):
        validate_url_safe("https://user:pass@example.com/")
    with pytest.raises(UnsafeUrlError):
        validate_url_safe("https://example.com:8443/")


# --- normalizers --------------------------------------------------------

def test_normalize_name():
    assert normalize_name("Acme Corp.") == "acme corp"
    assert normalize_name("  JOHN   Smith ") == "john smith"


def test_normalize_url_strips_tracking():
    assert (
        normalize_url("https://Example.com/Path/?utm_source=x&fbclid=y")
        == "https://example.com/Path"
    )


def test_email_validation():
    assert is_valid_email("hello@acme.com")
    assert not is_valid_email("not-an-email")
    assert not is_valid_email("a@b")
    assert not is_valid_email("x@y..com")


def test_extract_emails_dedupes():
    text = "Contact us at hello@acme.com or hello@acme.com, not at bad@."
    assert extract_emails(text) == ["hello@acme.com"]


def test_clean_title_strips_platform_suffix():
    assert clean_title("John Smith | LinkedIn", "LinkedIn") == "John Smith"
    assert clean_title("Acme Corp - YouTube", "YouTube") == "Acme Corp"
    assert clean_title("Ritu Rana (@ritudecoded) • Instagram", "Instagram") == "Ritu Rana"
    # Headlines are not names.
    assert clean_title("10 Best Digital Marketing Agencies in New York 2026", "Google") == ""


# --- deterministic query parser (all 5 spec queries) -------------------

SPEC_QUERIES = [
    ("Football lovers in Washington DC in USA", "Football", "Washington DC", "USA", "individual"),
    ("Digital marketing agency owners in New York USA", "Digital marketing", "New York", "USA", "business"),
    ("Startup founders in London UK", "Startup", "London", "UK", "business"),
    ("Cricket lovers in Ahmedabad India", "Cricket", "Ahmedabad", "India", "individual"),
    ("Restaurant owners in Dubai UAE", "Restaurant", "Dubai", "UAE", "business"),
]


@pytest.mark.parametrize("query,interest,city,country,target", SPEC_QUERIES)
def test_deterministic_parser(query, interest, city, country, target):
    parsed = parse_query_deterministic(query)
    assert parsed.interest == interest
    assert parsed.location.city == city
    assert parsed.location.country == country
    assert parsed.target_type == target


def test_deterministic_parser_no_location():
    parsed = parse_query_deterministic("Football lovers")
    assert parsed.interest == "Football"
    assert parsed.location.city == ""
    assert parsed.location.country == ""


# --- relevance scoring ---------------------------------------------------

def _understanding(**kwargs):
    base = {
        "interest": "Football",
        "audience": "Football lovers",
        "location": Location(city="Washington DC", state="District of Columbia", country="USA"),
        "target_type": "individual",
    }
    base.update(kwargs)
    return QueryUnderstanding(**base)


def test_relevance_high_for_matching_club():
    score = score_candidate(
        "DC United Supporters Club",
        "Washington DC football supporters club, match days at Audi Field",
        _understanding(),
    )
    assert score >= 0.7


def test_relevance_low_for_unrelated_result():
    score = score_candidate(
        "NFL .com | Official Site of the National Football League",
        "The official source for NFL news, video highlights and scores",
        _understanding(),
    )
    assert score < 0.30


def test_relevance_penalises_listicles():
    score = score_candidate(
        "Best Football Clubs in Washington DC",
        "Top 10 football clubs in Washington DC, reviews and ratings",
        _understanding(),
    )
    plain = score_candidate(
        "Washington DC Football Club",
        "Football club based in Washington DC, USA",
        _understanding(),
    )
    assert score < plain


# --- deduplication -------------------------------------------------------

def _prospect(name, location, links):
    return Prospect(
        name=name,
        location=location,
        social_link=[SocialLink(platform=p, link=u) for p, u in links],
        relevance_score=0.6,
    )


def test_dedupe_merges_same_name():
    a = _prospect("Acme Corp", "New York, USA", [("Google", "https://acme.com")])
    b = _prospect("Acme Corp.", "New York, USA", [("LinkedIn", "https://www.linkedin.com/company/acme")])
    merged = deduplicate([a, b])
    assert len(merged) == 1
    assert {link.platform for link in merged[0].social_link} == {"Google", "LinkedIn"}


def test_dedupe_keeps_same_name_different_city():
    a = _prospect("Riverside Cafe", "Dubai, UAE", [("Google", "https://riverside-dubai.example")])
    b = _prospect("Riverside Cafe", "London, UK", [("Google", "https://riverside-london.example")])
    assert len(deduplicate([a, b])) == 2


def test_dedupe_merges_shared_handle():
    a = _prospect("John Smith", "Washington DC, USA", [("LinkedIn", "https://www.linkedin.com/in/john-smith")])
    b = _prospect("J. Smith", "Washington DC, USA", [("X", "https://x.com/johnsmith")])
    # Different names, no shared handle -> no merge.
    assert len(deduplicate([a, b])) == 2
    c = _prospect("John Smith", "Washington DC, USA", [("LinkedIn", "https://www.linkedin.com/in/john-smith")])
    assert len(deduplicate([a, c])) == 1


def test_dedupe_keeps_different_linkedin_profiles_separate():
    """Regression: canonical_handle used to return only the first path
    segment, so every linkedin.com/in/<slug> collapsed to
    'linkedin.com/in' and all LinkedIn profiles merged into one."""
    a = _prospect(
        "INDIAN CRICKET LOVERS",
        "Ahmedabad, India",
        [("LinkedIn", "https://in.linkedin.com/in/indian-cricket-lovers-41481b296")],
    )
    b = _prospect(
        "Cricket Lover",
        "Ahmedabad, India",
        [("LinkedIn", "https://in.linkedin.com/in/cricket-lover-023b0a429")],
    )
    assert len(deduplicate([a, b])) == 2


# --- platform registry ---------------------------------------------------

def test_platform_for_url():
    assert platforms.platform_for_url("https://www.linkedin.com/in/jane") == "LinkedIn"
    assert platforms.platform_for_url("https://x.com/jane") == "X"
    assert platforms.platform_for_url("https://www.youtube.com/@channel") == "YouTube"
    assert platforms.platform_for_url("https://www.threads.net/@jane") == "Threads"
    assert platforms.platform_for_url("https://acme.com") is None


def test_is_profile_url():
    assert platforms.is_profile_url("https://www.linkedin.com/in/jane")
    assert not platforms.is_profile_url("https://www.linkedin.com/jobs")
    assert not platforms.is_profile_url("https://www.youtube.com/watch?v=abc")
    assert platforms.is_profile_url("https://www.youtube.com/@channel")
    assert platforms.is_profile_url("https://acme.com")


# --- schemas -------------------------------------------------------------

def test_request_rejects_empty_query():
    with pytest.raises(Exception):
        ProspectDiscoveryRequest(query="   ")


# --- API (TEST_MODE: mock LLM, no live search) ---------------------------

def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_root():
    body = client.get("/").json()
    assert body["endpoint"] == "POST /prospect-discovery"


def test_post_empty_query_is_422():
    response = client.post("/prospect-discovery", json={"query": "   "})
    assert response.status_code == 422
    assert response.json()["success"] is False


def test_post_mock_mode_returns_valid_shape():
    prospect_service._CACHE.clear()
    response = client.post(
        "/prospect-discovery", json={"query": "Football lovers in Washington DC in USA"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["query"] == "Football lovers in Washington DC in USA"
    assert body["total_prospects"] == 0  # no live search in TEST_MODE
    assert body["meta"]["mock"] is True
    assert body["meta"]["understanding"]["interest"] == "Football"


# --- orchestration with mocked search ------------------------------------

@pytest.mark.asyncio
async def test_discover_with_mocked_search(monkeypatch):
    prospect_service._CACHE.clear()

    async def fake_understand(query):
        return (
            QueryUnderstanding(
                interest="Football",
                audience="Football lovers",
                location=Location(city="Washington DC", state="District of Columbia", country="USA"),
                target_type="individual",
            ),
            {"provider": "mock", "model": "mock", "mock": True},
            {"prompt_tokens": 0, "completion_tokens": 0},
            0.0,
            "llm",
        )

    async def fake_search(query, count=None):
        return [
            search_service.SearchResult(
                title="DC United Supporters Club | Facebook",
                url="https://www.facebook.com/dcunitedsupporters",
                snippet="Washington DC football supporters club",
            ),
            search_service.SearchResult(
                title="NFL .com | Official Site of the National Football League",
                url="https://www.nfl.com",
                snippet="NFL news and scores",
            ),
        ], "bing"

    monkeypatch.setattr(prospect_service, "understand_query", fake_understand)
    monkeypatch.setattr(search_service, "search", fake_search)

    response = await prospect_service.discover("Football lovers in Washington DC in USA")
    assert response.success is True
    assert response.total_prospects == 1
    assert response.prospects[0].name == "DC United Supporters Club"
    assert response.prospects[0].social_link[0].platform == "Facebook"
    assert response.meta.platforms["general"].status == "ok"
