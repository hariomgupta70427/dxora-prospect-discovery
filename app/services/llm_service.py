"""LLM calls: NVIDIA Nemotron Ultra primary, Gemini fallback.

Both providers speak an OpenAI-compatible chat-completions shape
(Gemini via its OpenAI-compatibility endpoint). One small call per
discovery request (query understanding only — relevance scoring is
deterministic, see relevance_service, which is the cost-optimization
story in the README). Strict JSON output
(``response_format: {"type": "json_object"}``), temperature 0.2.
The response includes measured usage so the cost per request in the
README is measured, not guessed.

TEST_MODE returns a deterministic mock understanding — no network, no
key — for the test suite. The mock is labelled ``mock: true`` in the
response meta.
"""

import json
import re
import time

import httpx

from app.config import settings

SYSTEM_PROMPT = (
    "You are a query-understanding API for a prospect-discovery "
    "service. You receive one natural-language prospect search query "
    "and return ONLY a JSON object with these exact keys: "
    "\"interest\" (the topic, e.g. \"Football\"), \"audience\" (who is "
    "wanted, e.g. \"Football lovers\"), \"location\" (an object with "
    "\"city\", \"state\", \"country\" — empty strings when not stated), "
    "and \"target_type\" (\"individual\" when the audience is people who "
    "like/do something, \"business\" when it is owners, founders, "
    "agencies, restaurants or companies). Use ONLY what the query "
    "states — never invent a city, country or interest that is not in "
    "the query. No markdown, no commentary, JSON only."
)

MOCK_UNDERSTANDING = {
    "interest": "Football",
    "audience": "Football lovers",
    "location": {"city": "Washington DC", "state": "District of Columbia", "country": "USA"},
    "target_type": "individual",
}


class LlmError(Exception):
    """The LLM call failed (no key, HTTP error, bad JSON)."""


def _strip_fences(text: str) -> str:
    """Remove ```json fences and return the largest {...} block."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text).strip()
    if text.startswith("{"):
        return text
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


def _parse_json(text: str) -> dict:
    try:
        parsed = json.loads(_strip_fences(text))
    except json.JSONDecodeError as exc:
        raise LlmError(f"LLM did not return valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise LlmError("LLM returned JSON that is not an object")
    return parsed


async def _chat_completion(
    base_url: str, api_key: str, model: str, prompt: str, timeout: float = 90.0
) -> tuple[dict, dict | None, float]:
    """One OpenAI-compatible chat completion. Returns (parsed, usage, ms)."""
    started = time.monotonic()
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 512,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(base_url, json=payload, headers=headers)
    except httpx.RequestError as exc:
        # httpx timeout errors stringify to '' — include the class so
        # the failure is diagnosable in the meta/limits.
        raise LlmError(
            f"LLM request failed: {type(exc).__name__}: {exc}"
        ) from exc
    latency_ms = (time.monotonic() - started) * 1000
    if response.status_code != 200:
        raise LlmError(
            f"LLM API returned HTTP {response.status_code}: "
            f"{response.text[:300]}"
        )
    try:
        body = response.json()
    except ValueError as exc:
        raise LlmError("LLM API returned a non-JSON response") from exc
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LlmError(f"LLM response has no message content: {body}") from exc
    return _parse_json(content), body.get("usage"), latency_ms


async def understand_with_llm(query: str) -> tuple[dict, dict, dict | None, float]:
    """Run the query-understanding prompt.

    Returns (parsed_json, meta_dict, usage, latency_ms). Tries NVIDIA
    first, then Gemini when configured. Raises LlmError if nothing
    works. In TEST_MODE returns the deterministic mock.
    """
    if settings.test_mode:
        import copy

        return (
            copy.deepcopy(MOCK_UNDERSTANDING),
            {"provider": "mock", "model": "mock", "mock": True},
            {"prompt_tokens": 0, "completion_tokens": 0},
            0.0,
        )

    errors: list[str] = []
    if settings.nvidia_api_key:
        try:
            parsed, usage, latency = await _chat_completion(
                settings.nvidia_base_url,
                settings.nvidia_api_key,
                settings.nvidia_model,
                query,
            )
            return parsed, {
                "provider": "NVIDIA",
                "model": settings.nvidia_model,
                "mock": False,
            }, usage, latency
        except LlmError as exc:
            errors.append(f"NVIDIA: {exc}")
    if settings.gemini_api_key:
        try:
            parsed, usage, latency = await _chat_completion(
                "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                settings.gemini_api_key,
                settings.gemini_model,
                query,
            )
            return parsed, {
                "provider": "Gemini",
                "model": settings.gemini_model,
                "mock": False,
            }, usage, latency
        except LlmError as exc:
            errors.append(f"Gemini: {exc}")
    if not errors:
        raise LlmError(
            "no LLM API key is configured — set NVIDIA_API_KEY "
            "(or GEMINI_API_KEY) in .env"
        )
    raise LlmError("all LLM providers failed — " + "; ".join(errors))
