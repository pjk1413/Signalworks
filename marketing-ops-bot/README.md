# Marketing Ops Bot

Task-based marketing automation on Google Cloud Run. Bots run configurable tasks against ad and social platforms; every write is held for human approval.

## Status

**v1 complete** — backend, UI, and 30-minute schedule tick. Deploy with any cron that POSTs `/internal/tick` every 30 minutes.

## Local development (frontend)

```bash
# Terminal A — API
cd marketing-ops-bot/backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8080

# Terminal B — UI (proxies /api to :8080)
cd marketing-ops-bot/frontend
npm install
npm run dev
```

Open http://localhost:5173 — sign in with `BASIC_AUTH_USERNAME` / `BASIC_AUTH_PASSWORD`.

Production-style (API serves the built UI from `frontend/dist`):

```bash
cd frontend && npm run build
cd ../backend && uvicorn app.main:app --port 8080
```

Screens: **Bots**, **Bot detail**, **Task editor**, **Schedules**, **Approvals**, **Action log**.


```bash
cd marketing-ops-bot/backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # edit credentials as needed

# Run API
uvicorn app.main:app --reload --port 8080

# Tests
pytest
```

- `GET /health` — public (Cloud Run probes)
- `GET /api/ping` — requires HTTP Basic Auth (`BASIC_AUTH_USERNAME` / `BASIC_AUTH_PASSWORD`)

### Bot & Task API

| Method | Path | Notes |
|--------|------|--------|
| `POST` | `/api/bots` | Create bot |
| `GET` | `/api/bots` | List bots |
| `GET` | `/api/bots/{id}` | Get bot |
| `PATCH` | `/api/bots/{id}` | Update bot |
| `DELETE` | `/api/bots/{id}` | Delete bot (+ cascade tasks) |
| `POST` | `/api/bots/{id}/tasks` | Create task on bot |
| `GET` | `/api/bots/{id}/tasks` | List tasks for bot |
| `PATCH` | `/api/tasks/{id}` | Update task |
| `DELETE` | `/api/tasks/{id}` | Delete task |

All `/api/*` routes require Basic Auth.

### Runs & registry

| Method | Path | Notes |
|--------|------|--------|
| `GET` | `/api/task-types` | Capability registry for the task editor |
| `POST` | `/api/bots/{id}/run` | Body: `{"mode": "live"\|"test"}` — runs enabled tasks |
| `GET` | `/api/runs?bot_id=&date=` | Run history |
| `GET` | `/api/action-log?bot_id=&date=` | Combined runs + observations + proposed actions |

Google Ads reads use the real API when credentials are set; otherwise (or with `GOOGLE_ADS_USE_MOCK=true`) the adapter returns deterministic mock campaign metrics. Observation-only tasks behave the same in live and test mode — mode is recorded on the run for later write-path safety.

### Approvals (safety gate)

| Method | Path | Notes |
|--------|------|--------|
| `GET` | `/api/proposed-actions?status=pending` | Review queue (`status=all` for everything) |
| `POST` | `/api/proposed-actions/{id}/approve` | Approve → execute step (`executed` live / `simulated` test) |
| `POST` | `/api/proposed-actions/{id}/reject` | Reject; never calls a platform |

Invariant: task runs never call `execute_action`. Only approve in **live** mode does. Test-mode approve never calls the adapter.

### Schedules (30-minute slots)

Scheduling is **not** cron-on-the-task. An external cron hits the app every 30 minutes; due work lives in the Firestore `schedules` collection (editable via API or any DB UI).

| Field | Meaning |
|--------|---------|
| `bot_id` / `task_id` | What to run |
| `every_n_slots` | 1 = every 30m, 2 = hourly, 48 = daily, … |
| `next_run_at` | Due when `<= now` on a tick |
| `mode` | `test` or `live` for that schedule |
| `enabled` | Pause without deleting |

| Method | Path | Notes |
|--------|------|--------|
| `POST/GET/PATCH/DELETE` | `/api/schedules` | CRUD (Basic Auth) |
| `POST` | `/internal/tick` | Header `X-Tick-Token: $INTERNAL_TICK_TOKEN` |

Point your cron (Cloud Scheduler, crontab, etc.) at:

```bash
curl -X POST "https://YOUR_SERVICE/internal/tick" \
  -H "X-Tick-Token: $INTERNAL_TICK_TOKEN"
```

On each due row the tick runs the task, then sets `next_run_at` to the next aligned 30-minute boundary + `every_n_slots * 30m`. Inactive bots / disabled tasks are skipped but still advanced so they don’t hot-loop.

Firestore uses Application Default Credentials. For local use:

```bash
gcloud auth application-default login
# or set GOOGLE_APPLICATION_CREDENTIALS to a service account key
```

Default GCP project id: `marketing-ops-bot` (override with `GCP_PROJECT_ID`).

## Project layout

```
marketing-ops-bot/
  backend/
    app/
      main.py
      api/            # route modules (from step 2)
      core/           # config, db, auth, models, executor, …
      adapters/       # platform SDKs (from step 3+)
      task_types/     # capability registry (from step 3+)
    requirements.txt
    Dockerfile
  frontend/           # React + Vite (step 6)
  README.md
```

## Safety model (preview)

Observations are logged immediately. Proposed actions are always created as `pending` and only reach a platform write after explicit human approval. Test mode never sends writes, even when approved.
