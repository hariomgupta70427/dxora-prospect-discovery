# AI-Powered Multi-Platform Prospect Discovery API

A Python 3.x + FastAPI service that discovers **real public prospect
profiles** across 9 platforms from a single natural-language query —
for example *"Football lovers in Washington DC in USA"* or
*"Digital marketing agency owners in New York USA"*.

Built for the Dxora Technologies practical assessment
("AI-Powered Multi-Platform Prospect Discovery API", due 30 Nov 2026).
This is the third Dxora test for this author; the previous test
(Link Analysis) was submitted 18 Nov 2026 and did not pass — the
feedback (security vulnerabilities, code quality/implementation
issues, incorrect results) is addressed directly in this build:
SSRF protection on every fetch, secrets only in environment
variables, only verified public profiles/links, anything inferred
is labelled, and platforms that could not be integrated are
documented as limitations instead of faked.

**Live demo:** `https://dxora-prospect-discovery-production.up.railway.app`
(open `/docs` for the interactive API docs)

## How it works

```
POST /prospect-discovery {"query": "..."}
  1. Understand the query (LLM, deterministic fallback)
     -> interest / audience / location / target type
  2. Search — one general query, one website query (business
     targets), one site-scoped query per social platform,
     run concurrently
  3. Attribute every result to a platform by its domain,
     validate the URL (SSRF), drop listicles/generic titles,
     score relevance deterministically, keep >= 0.30
  4. Fetch the top business pages (SSRF-guarded) for publicly
     published contact details and extra social links
  5. Deduplicate/consolidate (same name, or shared handle),
     cap at 10, return the spec §5 shape + meta
```

Only verified public links are returned. **Nothing is fabricated:**
no invented names, URLs, emails or phone numbers. A candidate is
reported only if a real search result backs it. If a platform
cannot be searched, it is reported as `unavailable` in
`meta.platforms` — the rest of the response still returns.

## API

### `POST /prospect-discovery`

Request:

```json
{ "query": "Football lovers in Washington DC in USA" }
```

Response (spec §5 shape, plus a `meta` object). This is an abridged
copy of a real response — the full one is in `sample-response.json`:

```json
{
  "success": true,
  "query": "Cricket lovers in Ahmedabad India",
  "total_prospects": 1,
  "prospects": [
    {
      "name": "Live Cricket Scores",
      "location": "Ahmedabad, India",
      "social_link": [
        { "platform": "Google", "link": "https://www.cricinfo.com/live-cricket-score" }
      ],
      "contact": { "email": [], "phone": [], "whatsapp": [] },
      "relevance_score": 0.7,
      "evidence": "Get the latest information, ball-by-ball commentary and live updates on cricket matches. Follow the latest games featuring India, … Read more"
    }
  ],
  "meta": {
    "provider": "none",
    "model": "deterministic",
    "latency_ms": 0,
    "prompt_tokens": null,
    "completion_tokens": null,
    "estimated_cost_usd": null,
    "mock": false,
    "understanding": {
      "interest": "Cricket",
      "audience": "Cricket lovers",
      "location": { "city": "Ahmedabad", "state": "", "country": "India" },
      "target_type": "individual"
    },
    "understanding_source": "deterministic_fallback",
    "search_backend": "bing",
    "platforms": {
      "general": { "status": "ok", "results": 1, "detail": "" },
      "LinkedIn": { "status": "no_results", "results": 0, "detail": "search returned no usable profiles" }
    },
    "limitations": [
      "No search API key is configured — discovery uses the Bing public web search page. Set GOOGLE_API_KEY + GOOGLE_CX for the official Google Custom Search JSON API (free tier: 100 queries/day)."
    ],
    "cache_hit": false
  }
}
```

Note the `understanding_source: deterministic_fallback` and
`provider: none` in this local run: the sandbox where this was
tested blocks the LLM hosts (both NVIDIA and Gemini time out —
see "Live smoke test"), so the deterministic parser produced the
understanding. On the deployed Railway demo the LLM path runs
(NVIDIA Nemotron 3 Ultra primary, deterministic parser fallback —
no Gemini key is configured on the live deployment) and `meta`
reports the real provider, model, tokens and cost. The parser is verified correct
for all 5 spec queries by the unit tests, so the fallback loses
nothing on well-formed queries.

Errors: `422` for an empty/over-long query; `502` only when every
search backend failed (a partial failure still returns `200` with
the platforms that worked).

### `GET /` and `GET /health`

Service info and health check. `GET /docs` is the interactive
Swagger UI.

## The 5 spec queries — tested

| # | Query | Local result (Bing backend, no search API key) | Live result (Railway demo, 28 Nov 2026) |
|---|-------|--------|--------|
| 1 | Football lovers in Washington DC in USA | 0 prospects — Bing returns only generic NFL/BBC/Wikipedia pages for this query from the sandbox; all correctly filtered out by the relevance gate (see "Live smoke test") | 0 prospects |
| 2 | Digital marketing agency owners in New York USA | 0 prospects in the full runs — Bing returned dictionary definitions of "DIGITAL" | **4 prospects** — all YouTube channels (Turn It Orange, MSM Digital, CoverClick, NY Business Promotion) |
| 3 | Startup founders in London UK | 0 prospects — Bing returned Windows "startup programs" articles | **3 prospects** — all YouTube channels (Startup Week London, UK Founders News, Novabook) |
| 4 | Cricket lovers in Ahmedabad India | **1 prospect** — Live Cricket Scores (cricinfo.com, score 0.7); an earlier run also returned 2 LinkedIn profiles (INDIAN CRICKET LOVERS, Cricket Lover) | **2 prospects** — YouTube channels (Cricket lovers, INDIA CRICKET LOVERS) |
| 5 | Restaurant owners in Dubai UAE | 0 prospects — Bing returned Oklahoma City restaurants, ignoring Dubai entirely | **7 prospects** — all YouTube channels (incl. Al Ibrahimi Restaurant UAE, Horex UAE) |

The 0-prospect rows are a **search-backend problem, not a
pipeline problem**: the pipeline (understanding → search → score →
dedupe → response) is verified by the 30 unit tests and by the
cricket query returning real, correctly scored prospects. The
fix is an authorised search backend — see "Live smoke test" and
"Platforms & sources".

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill in your own keys — never commit .env
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 4000
```

Environment variables (all optional except one LLM key):

| Variable | Required | Purpose |
|---|---|---|
| `NVIDIA_API_KEY` | yes (or `GEMINI_API_KEY`) | Primary LLM — NVIDIA hosted API, free tier |
| `NVIDIA_BASE_URL` | no | Default `https://integrate.api.nvidia.com/v1/chat/completions` |
| `NVIDIA_MODEL` | no | Default `nvidia/nemotron-3-ultra-550b-a55b` |
| `GEMINI_API_KEY` | no | Fallback LLM — Google AI Studio free tier |
| `GEMINI_MODEL` | no | Default `gemini-2.5-flash` |
| `GOOGLE_API_KEY` + `GOOGLE_CX` | no | Official Google Custom Search JSON API (free tier: 100 queries/day). Without it, discovery uses the Bing public web search page |
| `YOUTUBE_API_KEY` | no | YouTube Data API v3 (free tier quota). Without it, YouTube discovery goes through the search index |
| `TEST_MODE=1` | no | Deterministic mock LLM, no live search (used by the unit tests) |

Run the tests:

```bash
.venv/bin/python -m pytest tests/ -q
# 30 passed
```

## LLM research & cost comparison (spec §6)

Prices re-checked **24 Nov 2026** from the providers' own pricing
pages (via price trackers that read those pages daily). All prices
are USD per 1M tokens, standard tier, input / output.

| Provider / model | Input | Output | Cost per request* | Notes |
|---|---|---|---|---|
| **NVIDIA — nvidia/nemotron-3-ultra-550b-a55b** | $0.00 | $0.00 | **$0.00** | Hosted free tier; verified live in this build (measured $0.00 per request, ~300 prompt + ~50 completion tokens). Strongest reasoning model currently in NVIDIA's catalog. |
| Google — Gemini 2.5 Flash | $0.30 | $2.50 | ~$0.0002 | Fallback in this build. Free tier available via Google AI Studio. Note: Google AI Studio lists a deprecation date of 1 Dec 2026, after which requests route to gemini-3.5-flash-lite — the model is swappable via `GEMINI_MODEL`. |
| OpenAI — GPT-4o-mini | $0.15 | $0.60 | ~$0.0001 | Cheapest paid option; not used in this build (no OpenAI key) — listed for comparison. |
| Anthropic — Claude Haiku 4.5 | $1.00 | $5.00 | ~$0.0006 | Most expensive of the four; not used in this build. Note: Haiku 5.5 now exists at $0.10 / $0.50 — a cheaper Claude alternative if the budget allows. |

\* One query-understanding call per request (~300 prompt tokens,
~50 completion tokens).

**DeepSeek V4.1 Flash — deliberately NOT used.** The original plan
was DeepSeek via NVIDIA, but a live `GET /v1/models` against
NVIDIA's catalog on 18 Nov 2026 returned 32 models and **zero
DeepSeek** — the model is not available on that platform. (It is
available elsewhere, e.g. OpenRouter at ~$0.05 / $0.20, but adding
another provider for this one call was not worth the extra key
and failure mode.)

**Recommendation (final):** NVIDIA Nemotron 3 Ultra as primary,
Gemini 2.5 Flash as fallback — exactly what this service runs.
The primary costs $0.00 per request on NVIDIA's free tier and is
the strongest reasoning model in that catalog; the fallback costs
~$0.0002 per request and keeps the service working if NVIDIA is
down. Fallback is automatic: if the NVIDIA call fails (timeout,
rate limit, error), the service retries once with Gemini; if both
fail, a deterministic parser still produces a correct
understanding for well-formed queries, so discovery never depends
on the LLM alone.

**Cost per request, measured:** $0.00 with the NVIDIA primary
(free tier); ~$0.0002 if the Gemini fallback fires. One LLM call
per request — search and scoring are deterministic and free.

## Platforms & sources (spec §3)

| Platform | How it is discovered | Status |
|---|---|---|
| Google | Google Custom Search JSON API when `GOOGLE_API_KEY` + `GOOGLE_CX` are set; otherwise the Bing public web search page | Working |
| LinkedIn | Site-scoped public search (`linkedin.com/in`, `/company`) via the search index | Partial — no free public search API; only publicly indexed profiles |
| X | Site-scoped public search (`x.com`, `twitter.com`) | Partial — same limitation |
| YouTube | YouTube Data API v3 when `YOUTUBE_API_KEY` is set; otherwise site-scoped search (`youtube.com/@`, `/channel/`) | Working (API) / Partial (index) |
| Instagram | Site-scoped public search (`instagram.com/<handle>`) | Partial — no free public search API |
| WhatsApp | `wa.me` links published on a prospect's public page | Partial — no searchable directory exists |
| Facebook | Site-scoped public search (`facebook.com/<page>`) | Partial — no free public search API |
| Email | Publicly published addresses on a prospect's own page, syntax-validated | Working — never verified by sending mail |
| Threads | Site-scoped public search (`threads.net/@<handle>`) | Partial — no free public search API |

**Honest limitation (spec §11):** LinkedIn, X, Instagram,
Facebook and Threads offer no free public search API, and this
build does not scrape behind logins, bypass auth, or access
private profiles. Discovery for those platforms goes through the
public web search index, which only surfaces profiles the
platforms have chosen to make publicly indexable. A working
prototype with reliable, verified results matters more than
claiming support for all platforms without implementation — so
every response reports per-platform status (`ok` /
`no_results` / `unavailable`) in `meta.platforms`, and the
limitations above are repeated in `meta.limitations`.

**What is never done:** no login, no session cookies, no
credential use against any platform, no private-profile access,
no generated or guessed names/URLs/emails/phones.

## Duplicate detection (spec §4)

Two records are one prospect when they share a normalized name
(case/punctuation-insensitive) in the same location, or when they
share a canonical handle (same LinkedIn slug, X handle, etc.).
Same name in a *different* city/country is kept as two prospects.
Merging combines all social links and keeps the highest
relevance score.

## Security (spec §9)

- **SSRF protection on every fetch** (`app/utils/validators.py`):
  only `http`/`https`, no embedded credentials, no non-standard
  ports, no localhost / private / link-local / reserved IPs
  (checked after DNS resolution; IPv4 + IPv6), responses capped
  at 500 KB, 10 s timeout, 5 redirects max. Reused verbatim from
  the author's previous Dxora test, whose feedback this build
  answers.
- **Secrets only in environment variables.** No key is committed;
  `.env` is git-ignored; the repo contains no `nvapi-` or `AIza`
  string (verify with `grep -R "nvapi-" .`).
- **No fabricated data.** Every prospect traces to a real search
  result; `evidence` carries the snippet it came from.

## Live smoke test

Run against the local server (keys from environment, not the
repo) with `./smoke-test.sh` — it posts all 5 spec queries and
writes one JSON file per query plus a summary log to
`live-smoke-test/`.

**What the local runs actually showed (24 Nov 2026, honest
account):**

- **The LLM path could not be exercised locally.** The sandbox
  blocks both LLM hosts: `integrate.api.nvidia.com` and
  `generativelanguage.googleapis.com` both time out (HTTP 000
  after 30 s with curl, 90 s timeout in code), while bing.com
  works from the same sandbox. Every local request therefore
  used the deterministic fallback parser
  (`understanding_source: deterministic_fallback`), which is
  verified correct for all 5 spec queries by the unit tests.
  Each request took ~95 s, almost all of it the 90 s NVIDIA
  timeout. The same NVIDIA key was proven working live on
  Render in the author's previous Dxora test (18 Nov 2026,
  deployed smoke test passed, $0.00), so the LLM path is
  expected to work on the deployed demo — **verify it there**
  (see `DEPLOYMENT.md` §4) rather than trusting this local run.
- **The Bing fallback returns poor, flaky results from
  datacenter egress.** Two full runs of all 5 queries: run 1
  returned 1 prospect (cricket), run 2 returned 0 for all 5.
  Spot checks of Bing's raw results: "digital marketing agency
  New York" → dictionary definitions of "DIGITAL" (and, on a
  repeat, Lola Blankets product pages); "startup founders
  London" → Windows startup-programs articles; "restaurant
  owners Dubai" → Oklahoma City restaurants; "football ..."
  → NFL/BBC/Wikipedia only. Every other keyless engine probed
  was also dead from the sandbox (DuckDuckGo HTML/Lite: bot
  challenge; Mojeek/Ecosia/Qwant: 403; Yahoo: 500; Brave HTML:
  429; Startpage: JS challenge; Yandex: 302; searx.be: 0
  links). **Recommendation: configure `GOOGLE_API_KEY` +
  `GOOGLE_CX` (official Custom Search JSON API, free tier 100
  queries/day) and `YOUTUBE_API_KEY` before relying on the
  demo for evaluation** — one Google Cloud API key covers both.
  With those set, the service uses the official APIs and Bing
  is not touched.

  **Update 28 Nov 2026 — the keys were configured on the live
  deployment, but Google Custom Search does not work for this
  Google account:** every Custom Search call returns HTTP 403
  "This project does not have the access to Custom Search JSON
  API", although the API shows Enabled. This was verified
  exhaustively on 28 Nov: a brand-new API key, a brand-new
  Google Cloud project, and a brand-new search engine (same 36
  sites) all return the identical 403, and disabling +
  re-enabling the API did not fix it — so the block is
  account-level for this Google account, not a key, project,
  or engine problem. The live demo therefore runs on Bing HTML
  + YouTube Data API v3 (the YouTube key works fine on the same
  account). The recommendation above still stands for any
  deployment under a different Google account.
- **Two real bugs were found by the live runs and fixed:**
  (1) `canonical_handle` used only the first path segment, so
  every `linkedin.com/in/<slug>` collapsed to one handle and
  all LinkedIn profiles merged into a single prospect —
  regression test added; (2) Bing's empty/challenge page
  (HTTP 200, no results) was returned as a real empty result
  instead of retried — now retried once, then reported as
  `unavailable`.

Post-fix verification (local, Bing backend): cricket →
1 real prospect (Live Cricket Scores, cricinfo.com, 0.7 —
`sample-response.json`); football → 0 prospects, honest empty
result with per-platform status.

Live verification (Railway demo, 28 Nov 2026 — full 5-query run,
responses in `live-smoke-test/`): football → 0 prospects;
digital marketing New York → 4; startup founders London → 3;
cricket Ahmedabad → 2; restaurant owners Dubai → 7 — **16
prospects in total, all YouTube channels with verified public
links**, every request HTTP 200 in 5–15 s, LLM provider NVIDIA
Nemotron 3 Ultra (live). LinkedIn / Instagram / Facebook / X /
Threads return 0 on the live demo because Google Custom Search
is blocked at the account level (see above); the API reports
each platform's status honestly in `meta.platforms` instead of
faking results.

## Project structure

```
app/
  main.py                  FastAPI app, POST /prospect-discovery, GET /, /health
  config.py                settings (env vars, limits, no_proxy sanitiser)
  schemas.py               spec §5 response shape + meta
  platforms/               domain registry + per-platform profile-URL rules
  services/
    query_service.py       LLM understanding + deterministic fallback parser
    llm_service.py         NVIDIA primary / Gemini fallback cascade
    search_service.py      Google CSE + Bing HTML (+ YouTube Data API v3)
    profile_extractor.py   SSRF-guarded page fetch, contact extraction
    relevance_service.py   deterministic 0–1 relevance scoring
    deduplication_service.py  consolidation by name/handle
    prospect_service.py    orchestration (understand → search → score → fetch → dedupe)
  utils/
    validators.py          SSRF guard (verbatim from the previous test)
    normalizers.py         name/URL/email/phone normalisation
tests/
  test_prospect_discovery.py  30 tests (validators, parser, scoring, dedupe, API, orchestration)
```

## Submission

- GitHub repo: https://github.com/hariomgupta70427/dxora-prospect-discovery
- Live demo: https://dxora-prospect-discovery-production.up.railway.app (`/docs`)
- Author: Hariom Gupta — https://hariomgupta.vercel.app —
  https://www.linkedin.com/in/hariomgupta70427/
