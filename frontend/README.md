# Email Sender System

Outbound-only bulk email sender for **your own authenticated SMTP mailboxes** (built for Hostinger Email).
React + Vite + TypeScript + Tailwind frontend, FastAPI backend, PostgreSQL, Redis + Celery workers, `aiosmtplib`.

**What it does not do:** no scraping, no inbox reading, no CRM, no spoofing, no spam-filter evasion.
"Sent" always means *accepted by the SMTP server* — never "delivered to the inbox".

## Contents
1. [Project layout](#project-layout)
2. [Run locally in VS Code](#run-locally-in-vs-code)
3. [Run with Docker Compose](#run-with-docker-compose)
4. [Hostinger settings and limits](#hostinger-settings-and-limits)
5. [Deploy: Render (backend) + Vercel (frontend)](#deploy)
6. [Render and SMTP (important)](#render-and-smtp)
7. [How sending, limits and safety work](#how-it-works)
8. [Operations: health, logs, key rotation](#operations)
9. [Test status (honest)](#test-status)
10. [Deliverability: SPF / DKIM / DMARC](#deliverability)

## Project layout
```
backend/    FastAPI app (app/), Alembic migrations, tests, Dockerfile
frontend/   React app (Vite), vitest tests, vercel.json
docker-compose.yml   local Postgres + Redis + API + worker + beat
render.yaml          Render Blueprint (API, worker, beat, Postgres, Redis)
.env.example         placeholders only – copy to .env
```

## Run locally in VS Code
Prerequisites: Python 3.13 (what the tests ran on; 3.12 should work but was not tested), Node 20+, PostgreSQL 15+, Redis 7+ (or use Docker Compose below just for Postgres/Redis: `docker compose up postgres redis`).

```bash
# 1. configuration
cp .env.example .env
cd backend
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
python -m app.cli generate-keys     # copy SECRET_KEY and ENCRYPTION_KEY into ../.env
# edit ../.env: set ADMIN_EMAIL / ADMIN_PASSWORD (min 10 chars) and DATABASE_URL

# 2. database
alembic upgrade head

# 3. run — four terminals, all inside backend/ with the venv active
python -m uvicorn app.main:app --reload --port 8000
celery -A app.core.celery_app:celery_app worker --loglevel=INFO --concurrency=4    # Windows: add  --pool=solo
celery -A app.core.celery_app:celery_app beat --loglevel=INFO

# 4. frontend (another terminal)
cd ../frontend
npm install
npm run dev                         # http://localhost:5173  (proxies /api to :8000)
```
The first administrator is created from `ADMIN_EMAIL`/`ADMIN_PASSWORD` when no user exists. You can also run
`python -m app.cli create-admin --email you@example.com` (prompts for the password) and
`python -m app.cli reset-password --email ...`. Remove `ADMIN_PASSWORD` from `.env` once you can log in.

**Your real Hostinger password goes only into the app's "Add sender account" form** (it is encrypted with
`ENCRYPTION_KEY` before it is stored) — never into `.env`, source code, chat or Git.

## Run with Docker Compose
```bash
cp .env.example .env     # fill SECRET_KEY, ENCRYPTION_KEY (python -m app.cli generate-keys), ADMIN_*
docker compose up --build
cd frontend && npm install && npm run dev
```
API: http://localhost:8000 (docs at /docs while `ENABLE_DOCS=true`). Migrations run automatically (`migrate` service).

## Hostinger settings and limits
| Setting | Value |
|---|---|
| SMTP host | `smtp.hostinger.com` (Hostinger Email). Titan Email uses `smtp.titan.email`. |
| Port / encryption | `465` SSL (preferred) or `587` STARTTLS |
| Username | the full mailbox address |
| From address | must equal the authenticated mailbox — the app enforces this |

Hostinger limits are **per mailbox, over a rolling 24 h window, and can change without notice** (check hPanel / their help pages for your plan):

| Plan (examples reported by Hostinger) | Approx. limit |
|---|---|
| Smallest plans | 100 / day |
| Business Starter | 1,000 / day |
| Business Standard / Premium | 3,000 / day |
| Titan Email | 50/hour & 300/day up to 300/hour & 1,000/day |
| cPanel email | 200/hour & 2,400/day shared by the whole plan |

New domains may get a smaller starting allowance. **500/day is only the app's default target, not a guarantee.**
Each sender account stores a *daily target*, a *provider daily limit* (+ "verified" tick), optional *hourly* and *per-minute*
limits and a delay. The effective cap is the **lowest** of them. **An account whose provider limit is not marked verified cannot be used in a campaign** (it can still send test emails).

## Deploy
### 1. Backend on Render
1. Push this repo to GitHub. In Render: **New → Blueprint**, select the repo (uses `render.yaml`): API (web), worker, beat, Postgres, Redis.
2. Fill the `sync:false` variables: `SECRET_KEY`, `ENCRYPTION_KEY` (`python -m app.cli generate-keys` locally), `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `CORS_ORIGINS` (your Vercel URL, no trailing slash), `PUBLIC_BASE_URL` (the API's https URL — used in unsubscribe links).
   The same values must be given to API, worker and beat (the blueprint declares them for all three; Render may ask you to enter each).
3. Migrations run as the API's **pre-deploy command** (`alembic upgrade head`).
4. Check `https://<api>/health` and `https://<api>/health/ready` (database + Redis).
5. After first login remove `ADMIN_PASSWORD`.

### 2. Frontend on Vercel
1. **Add New → Project**, import the repo, set **Root Directory = `frontend`** (framework Vite is detected).
2. Environment variable `VITE_API_URL` = your Render API URL (e.g. `https://emailsender-api.onrender.com`, no trailing slash).
3. Deploy, then put the Vercel URL into the API's `CORS_ORIGINS` and redeploy the API.

`frontend/vercel.json` provides SPA rewrites and security headers.

## Render and SMTP
**Render's free web services block outbound SMTP (ports 25, 465, 587).** The worker is the process that talks to Hostinger, so it must run on a **paid** instance (the blueprint uses `starter`). The API also hands "Test connection" / "Send test email" to the worker (`SMTP_VIA_WORKER=true`), so those buttons exercise the same network path as real campaigns.
**This has not been verified against a real Render deployment by the author of this code** — run *Test connection* and *Send test email* on your deployed worker before any campaign. Render's policies and plan names can change; check their current docs.

## How it works
* **Queue & limits** – each recipient becomes a job. A single dispatcher (Postgres advisory lock) reserves *send slots* at future times so no account exceeds its daily (local-calendar-day in the account's timezone), hourly or per-minute limit, or the minimum delay. Accounts are used round-robin by remaining capacity. Jobs are claimed with `FOR UPDATE SKIP LOCKED`.
* **No duplicate sends** – a job is moved QUEUED→SENDING in a committed transaction before SMTP; a second task for the same job does nothing. If the connection drops *during* DATA (or a worker crashes mid-send) the job becomes **Failed – unconfirmed** and is **never retried automatically**; you must press Retry and are warned it may be a duplicate.
* **Retries** – only temporary (4xx) replies and connection failures before DATA, exponential back-off (60 s doubling, max 3600 s), max 4 attempts (Settings). 5xx rejections are permanent; 550/551/553 add the address to the suppression list. Authentication failure flags the account and returns the job for another account.
* **Compliance** – consent confirmation required on every import; `List-Unsubscribe` + one-click POST headers and an unsubscribe link in every email; suppression list checked at campaign creation, dispatch and immediately before sending; optional footer (business name/address) in Settings.
* **Templates** – you write up to 10 (API + DB trigger enforce it). Each recipient is randomly assigned one *active* template at campaign creation; the choice is stored and never re-rolled. Placeholders: `{{email}}`, `{{unsubscribe_url}}`.
* **Security** – SMTP passwords Fernet-encrypted (key from env, rotation supported), never returned by the API or logged (log redaction); Argon2 password hashing; JWT in `sessionStorage` only; rate limiting; security headers; audit log; HTML previews in a sandboxed iframe; unencrypted SMTP refused in production.

## Operations
* **Health:** `/health` (liveness), `/health/ready` (DB + Redis; HTTP 503 when degraded).
* **Logs:** Plain-text lines to stdout (Render log streams / `docker compose logs`). Passwords, tokens and Authorization headers are redacted. The in-app *Email Logs* and *Audit log* pages show per-email and per-action history.
* **Monitoring ideas:** alert on `/health/ready` failing, on worker restarts, and on a growing count of "Failed" jobs on the dashboard.
* **Key rotation:** `ENCRYPTION_KEY=newKey,oldKey` → redeploy → `python -m app.cli rotate-keys` → later drop `oldKey`. Rotating `SECRET_KEY` logs everyone out and invalidates previously sent unsubscribe links.
* **Backups:** enable Render Postgres backups; the database holds logs, suppression list and encrypted credentials.

## Test status
Results from the author's sandbox (Linux, PostgreSQL 16 started locally, Redis 7, an `aiosmtpd` mock SMTP server). Nothing below was run against real Hostinger or a real deployment.

| Area | Status |
|---|---|
| Backend automated tests (`cd backend && pytest`) | **Passed** – see the final result in the delivery message |
| Real-stack end-to-end (`python scripts/e2e_local.py`: uvicorn + Celery worker/beat + Redis + 2 mock SMTP servers, 40-recipient campaign, pause/resume, duplicate check) | **Passed** 16/16 |
| Frontend typecheck, production build, vitest | **Passed** |
| `docker compose config` (syntax only) | **Passed** |
| Docker image build / `docker compose up` | **Not run** (no Docker daemon in the sandbox) |
| `render.yaml` accepted by Render | **Not run** – validate in the Render dashboard |
| Real Hostinger SMTP login / send | **Needs your Hostinger credentials** – not run |
| Real send-rate behaviour vs. your plan's limits | **Needs Hostinger credentials** – not run |
| SMTP reachability from the Render worker | **Needs deployment** – not run |
| Vercel ↔ Render CORS and unsubscribe links in production | **Needs deployment** – not run |
| Inbox placement / spam-folder rate | **Not testable here**, depends on your domain reputation |
| Browser/manual UI testing | **Not run** (only automated component tests) |

### Testing with real Hostinger safely
1. Add the mailbox in the app (password typed into the form only).
2. *Test connection*, then *Send test email* to an address you own.
3. Create a list with 2–3 of your own addresses and run a small campaign; check the Sent folder and the receiving inboxes.
4. Only then scale up, keeping the provider limit set to your real plan.

## Deliverability
Authentication is on your domain, not in this app. In Hostinger/DNS make sure **SPF, DKIM and DMARC** are set for the sending domain, use a real From name/address and postal footer, send only to people who agreed to hear from you, and ramp volume up gradually. Good practice reduces spam-folder placement; it cannot guarantee inbox delivery.
