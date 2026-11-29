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
