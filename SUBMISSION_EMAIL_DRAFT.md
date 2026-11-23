# DRAFT — submission email for the Dxora retest (DO NOT SEND)

**Status: DRAFT ONLY.** The parent agent sends this only after
Hariom approves the exact text, and only after the GitHub repo is
public and the Render demo is verified live. Do not send before
the two follow-ups below are done by Hariom himself.

## Before sending — Hariom must do these first

1. Follow Dxora on LinkedIn: https://www.linkedin.com/company/dxora-technologies
2. Follow CREST on Instagram: https://www.instagram.com/crestspot/

The email below mentions the follows. Do NOT send it until both
are actually done — the previous submission claimed them before
they were done, and that must not be repeated.

## Recipients

- **To:** hr@chivoxai.com
- **Subject:** Hariom Gupta - Python Practical Prospect Discovery Test Review

## Body

```
Hello Dxora Team,

Thank you for the opportunity to reattempt the practical assessment.
Please find my submission for the AI-Powered Multi-Platform Prospect
Discovery API below.

GitHub repository:
https://github.com/hariomgupta70427/dxora-prospect-discovery

Live deployed demo:
https://dxora-prospect-discovery.onrender.com

Interactive API docs:
https://dxora-prospect-discovery.onrender.com/docs

What the API does
-----------------
POST /prospect-discovery takes {"query": "..."} and returns
structured JSON of real public prospect profiles across 9
platforms (Google, LinkedIn, X, YouTube, Instagram, WhatsApp,
Facebook, Email, Threads), with duplicates consolidated into a
single record per prospect. Only verified public links are
returned — nothing is fabricated. Every response also reports
per-platform status and honest limitations in its meta object.

Query understanding is done by an LLM (NVIDIA Nemotron 3 Ultra,
with Gemini 2.5 Flash as fallback and a deterministic parser as
a final fallback), relevance is scored deterministically, and
all 5 spec queries were tested end to end against the local
service (football lovers in Washington DC, digital marketing
agency owners in New York, startup founders in London, cricket
lovers in Ahmedabad, restaurant owners in Dubai). The full
responses are in live-smoke-test/ in the repo, and the README
documents the LLM comparison (4 providers, prices re-checked
24 Nov 2026), the platform sources, and the limitations.

How this build answers the feedback on my previous test
--------------------------------------------------------
- Security: SSRF protection on every fetch (URL validation
  after DNS resolution, no private/localhost targets, response
  size and timeout caps), and all secrets only in environment
  variables — nothing is committed to the repo.
- Code quality: the pipeline is split into small services
  (query understanding, search, extraction, scoring,
  deduplication, orchestration) with 30 unit tests, all passing.
- Correctness: only verified public profiles are returned, with
  the search snippet as evidence; anything inferred is labelled,
  and platforms that could not be integrated are documented as
  limitations rather than faked.

I have also followed Dxora on LinkedIn and CREST on Instagram,
as required:
- LinkedIn: https://www.linkedin.com/in/hariomgupta70427/
- Instagram: https://www.instagram.com/hariomgupta70427/

Thank you for your time and consideration. I would welcome the
chance to discuss the implementation.

Best regards,
Hariom Gupta
Full-Stack Developer — Flutter, React, Next.js, n8n
New Delhi, India
Phone: +91 9315175199
Portfolio: https://hariomgupta.vercel.app
GitHub: https://github.com/hariomgupta70427
LinkedIn: https://www.linkedin.com/in/hariomgupta70427/
```
