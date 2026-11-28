# Deployment — dxora-prospect-discovery

The repo is ready locally. The push to GitHub and the deploy
need a signed-in browser session, so they are done by the parent
agent — this file gives the exact steps, in order.

**Live deployment (28 Nov 2026): Railway, not Render.**
Render's free instance hours were exhausted in November
(772.52/750 h), so both existing Render services are suspended
and no new free Render service can be created until the December
reset — after the 30 Nov deadline. The retest demo therefore
runs on Railway (free trial, $5/30 days, no card): project
`divine-tranquility`, service `dxora-prospect-discovery`,
https://dxora-prospect-discovery-production.up.railway.app.
This file's Render sections below are kept for reference only.

## 0. Preconditions (check first)

- Signed in to GitHub as **hariomgupta70427** (the main account,
  26 repos). Verify the account name on github.com before pushing —
  never push to another account (the saved vault login belongs to
  `harshitagupta4856`, which is NOT this account).
- Signed in to Railway via GitHub as hariomgupta70427 (trial
  account, created 28 Nov 2026).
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

## 3. Deploy on Railway (free trial) — what was actually done 28 Nov 2026

1. Railway dashboard → New Project → Deploy from GitHub repo →
   connect `hariomgupta70427/dxora-prospect-discovery` (GitHub App
   installed for that repo only). Service name:
   `dxora-prospect-discovery`, region US East. A public domain is
   generated automatically.
2. Set environment variables on the service: **NVIDIA_API_KEY**
   (copied from the suspended Render test-2 service's Environment
   page, never from chat). Railway auto-detects NVIDIA_BASE_URL,
   NVIDIA_MODEL and PYTHON_VERSION from the repo. **GOOGLE_API_KEY,
   GOOGLE_CX, YOUTUBE_API_KEY** were also set from the existing
   Google Cloud project — note Google Custom Search returns HTTP
   403 account-level for this Google account (see README, "Live
   smoke test"), so the live demo effectively runs on Bing +
   YouTube; the variables are kept because the code uses them
   when they work. No GEMINI_API_KEY exists anywhere; per the
   README, NVIDIA alone is sufficient.
3. **Start-command fix (Railway-side, no repo change):**
   Railway's auto-detected start command
   `uvicorn app.main:app --host 0.0.0.0 --port $PORT` crashes
   (no shell expansion). In Railway Settings → Deploy, change it
   to `sh -c "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-4000}"`
   and redeploy. The service then starts and the deployment shows
   ACTIVE.
4. Railway auto-redeploys on every push to `main`.

### 3b. Deploy on Render (free tier) — NOT usable in Nov 2026

Kept for reference; free instance hours are exhausted
(772.52/750 h) and both existing services are suspended.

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

Railway services do not sleep on the free trial, so no warm-up
is needed — but verify after every redeploy:

```bash
curl -s https://dxora-prospect-discovery-production.up.railway.app/health
# {"status":"ok"}
curl -s https://dxora-prospect-discovery-production.up.railway.app/docs -o /dev/null -w "%{http_code}\n"
# 200
```

Live smoke test (at least 2 of the 5 spec queries — the local
smoke test already covered all 5; re-run 2 live to prove the
deployed service works end to end):

```bash
curl -s -X POST https://dxora-prospect-discovery-production.up.railway.app/prospect-discovery \
  -H 'Content-Type: application/json' \
  -d '{"query": "Football lovers in Washington DC in USA"}'
curl -s -X POST https://dxora-prospect-discovery-production.up.railway.app/prospect-discovery \
  -H 'Content-Type: application/json' \
  -d '{"query": "Startup founders in London UK"}'
```

Each request takes 5–80 s (one LLM call + several searches +
page fetches). Expect HTTP 200, `success: true`, and real
prospects with public links. If a request returns 502, check the
Railway logs for the LLM/search error — the most likely cause is
a missing or wrong NVIDIA_API_KEY.

Live verification done 28 Nov 2026: all 5 spec queries run
against the Railway demo — 16 prospects in total (football 0,
digital marketing New York 4, startup founders London 3,
cricket Ahmedabad 2, restaurant owners Dubai 7), all YouTube
channels with verified links; responses in `live-smoke-test/`.

Note the deployed URL: `https://dxora-prospect-discovery-production.up.railway.app`
(Railway project `divine-tranquility`, service
`dxora-prospect-discovery`).

## 5. Keep-alive (not needed on Railway)

Railway does not sleep idle services on the free trial, so no
keep-alive cron is needed for this demo. (The 10-minute
`dxora-demo-keep-alive` cron that exists pings the OLD test-2
Render demo, which is suspended; it is unrelated to this
deployment.)

## 6. After submission

Do NOT stop the old test-2 keep-alive (`dxora-demo-keep-alive`)
or the unfollow reminder (`dxora-unfollow-check`, Sun 29 Nov
19:00 IST) until Hariom decides — the old demo is the only live
proof of test 2 and the follows are still owed.
