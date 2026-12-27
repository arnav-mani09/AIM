# AIM Backend (FastAPI)

Python FastAPI stack for stats ingestion, JWT auth, and AI-model orchestration.

## Local setup

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

The API expects a PostgreSQL database reachable with the DSN stored in `DATABASE_URL`.

Authorized direct-download film import is disabled by default. See
[configuration, API contract and security limits](docs/film-import.md).

Session validation honors inactive accounts and validates expiration and user
IDs before resolving protected requests. See
[session boundaries and offline coverage](docs/auth-session-boundaries.md).
Email application logs omit recipients and account-action links, including
unconfigured delivery; see [email-log privacy](docs/email-log-privacy.md).
New manual/CSV game events retain explicit team ownership, including playerless
events; see [ownership and revision 0023 rollout](docs/manual-possession-ownership.md).

## Deploying

Render deploys this folder (Root Directory `backend`) when a push to `main`
changes something under `backend/`; changes elsewhere do not trigger the backend
workflow. Migrations are not automatically applied by that workflow.

Before applying migrations, independently confirm the intended database target,
review the migration rollout and drain incompatible writers. A local `.env` or
Supabase hostname does not establish that it is the running backend's production
database. Do not run `alembic upgrade head` against an unidentified target.

After an authorized rollout, verify the intended deployed commit on `/health`
and the scoped film-database compatibility response on `/ready`. Liveness alone
does not establish readiness. See [release preflight](docs/release-preflight.md),
the root [launch checklist](../LAUNCH_CHECKLIST.md), and the
[coach demo runbook](../COACH_DEMO_RUNBOOK.md) for the separate storage, worker,
full-game playback and accuracy gates.
