"""Query understanding (spec §4.1): turn the natural-language query
into structured parameters — interest, audience, location, target
type.

Primary path: one small LLM call (see llm_service). Fallback path:
a deterministic parser, used when no LLM key is configured or the
LLM call fails. The fallback is deliberately simple and honest about
its limits — it splits on ' in ' and strips role words — and the
response meta records which path was used (``understanding_source``),
so a reader can tell whether the understanding came from the model
or from the rule-based parser.
"""

import re

from pydantic import ValidationError

from app.schemas import Location, QueryUnderstanding
from app.services.llm_service import LlmError, understand_with_llm

# Trailing role words stripped from the audience phrase to get the
# interest: "Football lovers" -> "Football", "Restaurant owners" ->
# "Restaurant", "Digital marketing agency owners" -> "Digital marketing".
_ROLE_WORDS = (
    "lovers",
    "enthusiasts",
    "fans",
    "owners",
    "founders",
    "agency owners",
    "agencies",
    "business owners",
    "professionals",
    "players",
)

_BUSINESS_HINTS = (
    "owner",
    "founder",
    "agency",
    "agencies",
    "restaurant",
    "company",
    "companies",
    "business",
    "startup",
    "store",
    "clinic",
)


def parse_query_deterministic(query: str) -> QueryUnderstanding:
    """Rule-based parse. 'X in City[, State][, Country]' or
    'X in City Country' (space-separated country). Never invents a
    location: anything it cannot parse stays an empty string."""
    text = query.strip()
    # Split on every ' in ': "Football lovers in Washington DC in USA"
    # -> ["Football lovers", "Washington DC", "USA"]; "Startup
    # founders in London UK" -> ["Startup founders", "London UK"].
    segments = re.split(r"\s+in\s+", text, flags=re.IGNORECASE)
    audience_part = segments[0].strip()
    location_segments = [s.strip() for s in segments[1:] if s.strip()]

    # Location: comma-separated, or space-separated 'City Country'.
    city, state, country = "", "", ""
    if len(location_segments) >= 2:
        # e.g. ["Washington DC", "USA"] or ["Austin", "Texas", "USA"]
        city = location_segments[0]
        country = location_segments[-1]
        if len(location_segments) > 2:
            state = " ".join(location_segments[1:-1])
    elif len(location_segments) == 1:
        location_part = location_segments[0]
        parts = [p.strip() for p in location_part.split(",") if p.strip()]
        if len(parts) >= 3:
            city, state, country = parts[0], parts[1], parts[2]
        elif len(parts) == 2:
            city, country = parts[0], parts[1]
        elif len(parts) == 1:
            tokens = parts[0].split()
            if len(tokens) >= 2:
                city, country = " ".join(tokens[:-1]), tokens[-1]
            else:
                city = parts[0]

    # Interest: audience minus trailing role words.
    interest = audience_part
    lowered = interest.lower()
    for word in sorted(_ROLE_WORDS, key=len, reverse=True):
        if lowered.endswith(word):
            interest = interest[: -len(word)].strip()
            lowered = interest.lower()
            break
    # 'agency owners' -> 'agency' still reads as a role; drop it too.
    if interest.lower().endswith(" agency"):
        interest = interest[: -len(" agency")].strip()
    if not interest:
        interest = audience_part

    target_type = (
        "business"
        if any(h in audience_part.lower() for h in _BUSINESS_HINTS)
        else "individual"
    )
    return QueryUnderstanding(
        interest=interest,
        audience=audience_part,
        location=Location(city=city, state=state, country=country),
        target_type=target_type,
    )


async def understand_query(
    query: str,
) -> tuple[QueryUnderstanding, dict, dict | None, float, str]:
    """Return (understanding, llm_meta, usage, latency_ms, source).

    ``source`` is 'llm' when the model answered, or
    'deterministic_fallback' when the LLM was unavailable. The LLM
    result is validated against the schema; a malformed model reply
    also falls back (and is recorded as such in the meta).
    """
    try:
        parsed, meta, usage, latency = await understand_with_llm(query)
        try:
            understanding = QueryUnderstanding.model_validate(parsed)
        except ValidationError:
            raise LlmError("LLM understanding failed schema validation")
        # The model must not invent a location the query never stated:
        # if the query has no ' in ' clause, force empty location.
        if " in " not in query.lower():
            understanding.location = Location()
        return understanding, meta, usage, latency, "llm"
    except LlmError:
        return (
            parse_query_deterministic(query),
            {"provider": "none", "model": "deterministic", "mock": False},
            None,
            0.0,
            "deterministic_fallback",
        )
