"""Deterministic relevance scoring (spec §4.5).

No LLM call: the score is computed from token overlap between the
query understanding and the candidate's title + snippet (+ fetched
page title when available). Deterministic scoring is a deliberate
cost choice — it keeps the request to ONE LLM call (query
understanding) instead of one call per candidate, which is the main
cost optimization in the README.

Scoring (0-1, clamped):
- interest tokens present: up to 0.40 (proportional)
- location — city present: 0.25; country present: 0.15
- audience tokens present: up to 0.10
- profile/website record (not a listicle): 0.10
Penalties:
- listicle/directory titles ('best', 'top 10', 'list of', 'directory',
  'near me', 'reviews'): -0.25
- generic titles ('home', 'welcome'): -0.20

``MIN_RELEVANCE_SCORE`` (default 0.30) is the cutoff, documented in
the README. Scores are returned per prospect so the result is
auditable.
"""

import re

from app.schemas import QueryUnderstanding

_LISTICLE_WORDS = (
    "best ",
    "top 10",
    "top-10",
    "list of",
    "directory",
    "near me",
    "reviews",
    "cheapest",
)
_GENERIC_TITLES = {"home", "welcome", "index", "untitled"}


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def score_candidate(
    title: str,
    snippet: str,
    understanding: QueryUnderstanding,
    page_title: str = "",
) -> float:
    """Deterministic 0-1 relevance score for one candidate."""
    text = f"{title} {snippet} {page_title}".lower()
    tokens = _tokens(text)

    interest_tokens = _tokens(understanding.interest)
    audience_tokens = _tokens(understanding.audience)
    score = 0.0

    if interest_tokens:
        hit = len(interest_tokens & tokens) / len(interest_tokens)
        score += 0.40 * hit
    if audience_tokens:
        hit = len(audience_tokens & tokens) / len(audience_tokens)
        score += 0.10 * hit

    city = understanding.location.city.lower().strip()
    country = understanding.location.country.lower().strip()
    location_seen = False
    if city and city in text:
        score += 0.25
        location_seen = True
    elif country and country in text:
        score += 0.15
        location_seen = True
    elif country and _tokens(country) and _tokens(country) & tokens:
        score += 0.10
        location_seen = True

    score += 0.10  # a real record (title + URL) is worth something

    # A location-specific query with NO location evidence in the
    # candidate is not a prospect, however well the interest matches
    # (e.g. nfl.com matches 'Football' but says nothing about
    # Washington DC). Cap such candidates below the cutoff.
    if (city or country) and not location_seen:
        score = min(score, 0.25)

    lowered_title = title.lower()
    if any(word in lowered_title for word in _LISTICLE_WORDS):
        score -= 0.25
    if lowered_title.strip() in _GENERIC_TITLES:
        score -= 0.20

    return max(0.0, min(1.0, round(score, 3)))
