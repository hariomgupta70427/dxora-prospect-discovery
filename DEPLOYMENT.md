# Deployment — dxora-prospect-discovery

The repo is ready locally. The push to GitHub and the Render deploy
need a signed-in browser session, so they are done by the parent
agent — this file gives the exact steps, in order.

## 0. Preconditions (check first)

- Signed in to GitHub as **hariomgupta70427** (the main account,
  26 repos). Verify the account name on github.com before pushing —
  never push to another account (the saved vault login belongs to
  `harshitagupta4856`, which is NOT this account).
- Signed in to Render as the account used for the test-2 service
  `dxora-link-analysis` (Render via GitHub sign-in).
- The local repo at
  `~/workspace/goals/hiredoor-job-applications/files/dxora-prospect-discovery/`
  has no `.env` file: run `git status` in it and confirm `.env`
  is absent / ignored. Run `grep -R "nvapi-" --exclude-dir=.venv .`
  and `grep -R "AIza" --exclude-dir=.venv .` — both must return
  nothing.

## 1. Create the public GitHub repo

1. Go to https://github.com/new
2. Owner: **hariomgupta70427**
3. Repository name: **dxora-prospect-discovery**
4. Description: `AI-Powered Multi-Platform Prospect Discovery API — FastAPI. Discovers real public prospect profiles across 9 platforms from a natural-language query. Dxora practical test.`
5. Visibility: **Public**
6. Do NOT initialise with a README / .gitignore / licence
   (the local repo already has them).
7. Create repository.

## 2. Push from the local repo

From the project directory (the commit is already made locally):

```bash
cd ~/workspace/goals/hiredoor-job-applications/files/dxora-prospect-discovery
git remote add origin https://github.com/hariomgupta70427/dxora-prospect-discovery.git
git branch -M main
git push -u origin main
```

Verify on GitHub: https://github.com/hariomgupta70427/dxora-prospect-discovery
— 40+ files, no `.env` in the file list, README rendering.

## 3. Deploy on Render (free tier)

Option A — Blueprint (render.yaml is in the repo):

1. Render dashboard → New → Blueprint → connect the
   `dxora-prospect-discovery` repo.
2. It will create a web service named `dxora-prospect-discovery`.
3. When asked for env vars, set **NVIDIA_API_KEY** (the same key
   already on the `dxora-link-analysis` service — copy it from
   that service's Environment page, never from chat) and
   **GEMINI_API_KEY** (fallback; same source). Leave the rest to
   render.yaml.
4. Deploy. First build takes a few minutes.

Option B — manual web service (if Blueprint is unavailable):

1. New → Web Service → connect the repo.
2. Name: `dxora-prospect-discovery`, Region: any, Branch: main,
   Runtime: Python, Build command:
   `pip install -r requirements.txt`, Start command:
   `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
3. Instance type: Free.
4. Environment variables: NVIDIA_API_KEY, GEMINI_API_KEY (as above),
   NVIDIA_BASE_URL=`https://integrate.api.nvidia.com/v1/chat/completions`,
   NVIDIA_MODEL=`nvidia/nemotron-3-ultra-550b-a55b`,
   PYTHON_VERSION=`3.12.3`.
5. Create Web Service.

## 4. Verify the live demo (do this before submitting)

Free-tier services sleep after ~15 minutes idle — wait for the
deploy to finish, then warm it up:

```bash
curl -s https://dxora-prospect-discovery.onrender.com/health
# {"status":"ok"}
curl -s https://dxora-prospect-discovery.onrender.com/docs -o /dev/null -w "%{http_code}\n"
# 200
```

Live smoke test (at least 2 of the 5 spec queries — the local
smoke test already covered all 5; re-run 2 live to prove the
deployed service works end to end):

```bash
curl -s -X POST https://dxora-prospect-discovery.onrender.com/prospect-discovery \
  -H 'Content-Type: application/json' \
  -d '{"query": "Football lovers in Washington DC in USA"}'
curl -s -X POST https://dxora-prospect-discovery.onrender.com/prospect-discovery \
  -H 'Content-Type: application/json' \
  -d '{"query": "Startup founders in London UK"}'
```

Each request takes 30–120 s (one LLM call + several searches +
page fetches). Expect HTTP 200, `success: true`, and real
prospects with public links. If a request returns 502, check the
Render logs for the LLM/search error — the most likely cause is
a missing or wrong NVIDIA_API_KEY.

Note the deployed URL: `https://dxora-prospect-discovery.onrender.com`
(confirm the exact subdomain in the Render dashboard — it may
differ if the name was taken).

## 5. Keep-alive (optional, mirrors test 2)

The free tier sleeps after 15 idle minutes. If the demo must stay
warm until the 30 Nov deadline, add a cron that GETs the `/health`
endpoint every 10 minutes, and remove it after the test concludes.

## 6. After submission

Do NOT stop the old test-2 keep-alive (`dxora-demo-keep-alive`)
or the unfollow reminder (`dxora-unfollow-check`, Sun 29 Nov
19:00 IST) until Hariom decides — the old demo is the only live
proof of test 2 and the follows are still owed.
