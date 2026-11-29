# PROMPTLY

PROMPTLY is a working AI agent marketplace. A user describes an outcome, attaches optional files, reviews a capability-matched execution plan and credit quote, then approves a real multi-agent run.

## What it does

- Breaks natural-language requests into typed, dependency-aware steps.
- Selects agents by capability, input compatibility, and cost.
- Requires approval before execution.
- Passes real artifacts between agents.
- Tracks each step and combines the final result.

The shared registry currently includes Paper to Dataset, two summarization options, Polyglot translation, and Data Scout CSV analysis. The PDF agent is discipline-neutral and returns searchable text plus a structured database of metadata, sections, pages, and provenance.

## Run locally

On Windows, run `start.bat`. On macOS or Linux, run `./start.sh`.

You can also start each service directly:

```bash
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm install
npm run dev
```

The bundled agents run locally without AI-provider API keys. For a fresh database, the default configuration uses `promptly.db`. Existing local `.env` files are not overwritten.

Open http://localhost:5173. API documentation is available at http://localhost:8000/docs.

## Verification

```bash
cd backend && python -m pytest -q
cd frontend && npm run build
```

## Docker development

Copy `backend/.env.example` to `backend/.env` if it does not exist, then run `docker compose up --build` from the repository root. The frontend is available at http://localhost:5173 and the backend at http://localhost:8000.

## Live GitHub sync (Windows, opt-in)

Run `start.bat --sync` to start the app and an additional GitHub sync window. If both servers are already running, run `sync.bat` separately. The watcher checks the `capstone` remote's `main` branch every 10 seconds and fast-forwards a clean local `main` checkout only. It never resets, stashes or pushes local changes. Keep the sync window open, and close it to stop syncing. Only enable this for a repository whose contributors you trust: incoming code is run by the local development servers.

Vite hot reload and Uvicorn reload pick up most source changes automatically. Refresh the browser if necessary. Dependency, environment or startup changes may require stopping the servers and watcher and rerunning `start.bat --sync`.

## Authentication

Registration requires a valid email, a nonblank full name and a password of at least eight characters (maximum 72 UTF-8 bytes). Email lookup is case-insensitive. JWT sessions expire after eight hours by default; protected endpoints require a valid session. Development automatically generates a persistent signing key in the ignored uploads directory if no strong key is configured. Existing sessions using a placeholder key will need to log in again. For public deployment set APP_ENV=production and a strong, unique SECRET_KEY; use HTTPS and add deployment-level rate limiting. The current browser session uses a persisted bearer token, not server-side refresh or revocation.
