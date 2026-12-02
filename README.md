# PROMPTLY

PROMPTLY is an agent discovery marketplace. Users describe a goal, set price, quality and speed preferences, confirm the interpreted request, compare compatible agents and explicitly choose to run one.

## Discovery and execution

- Step 1: describe the request and configure the per-run price cap, quality/price tradeoff, speed preference and expected input format.
- Step 2: review and confirm LLM-based interpretation; no execution or charge.
- Step 3: compare capability-compatible, budget-filtered agents ranked by preference. Quality and latency are registry estimates, not benchmarks.
- Step 4: choose a free trial or purchase a single run, provide the input and explicitly authorize execution. One successful free trial per account per agent.
- Each account starts with 200 virtual credits. Successful paid executions debit the wallet atomically and save results; failed runs do not charge. There is no real payment.
- Prior outputs can be selected manually for related text tasks. The orchestrator never executes agents.

The current registry contains PDF extraction, two extractive summarizers, LLM-powered translation, and CSV analysis. Requests, wallets and successful runs persist in the configured database.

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

PDF extraction, summarization and CSV analysis execute locally; translation uses OpenAI. Request interpretation uses the OpenAI API; configure a backend-only API key before making discovery requests. For a fresh database, the default configuration uses `promptly.db`. Existing local `.env` files are not overwritten.

Open http://localhost:5173. API documentation is available at http://localhost:8000/docs.

## Verification

```bash
cd backend && python -m pytest -q
cd frontend && npm run build
```

## Adaptive learning and experiments

Open **Learning Lab** at http://localhost:5173/learning after signing in. The marketplace's adaptive option uses a personal contextual bandit, with separate regularized linear models for each agent and capability:

- Quality learns from explicit 1–5 ratings. Missing feedback stays unknown; successful runs do not automatically receive a positive quality label.
- Speed learns from every successful run's measured execution time. Reliability learns from every recorded success or provider/processing failure. Invalid-input rejections are excluded.
- Expected reward is `P(success) × (wQ × quality + wC × cost efficiency + wS × speed efficiency)`. Components are recombined with the current preferences, so older ratings remain useful when priorities change. Listed prices are used even for free trials.
- Recent evidence gets more weight: observations halve in weight after 100 subsequent attempts for the same capability. Other capabilities do not age that evidence. The active window contains the latest 2,000 attempts per account. Static mode preserves the catalog order; adaptive mode falls back to it when eligible agents lack observations or only one option exists.

The component LinUCB variant adds a bounded optimistic exploration bonus. This is an engineering heuristic, not a calibrated confidence interval or an implementation of the formal D-LinUCB confidence bound. Observations rebuild policy state on demand; a delayed rating adds a quality label to the original attempt without duplicating speed or reliability evidence. New observations snapshot catalog priors and the recommendation at execution time. Existing observations are still usable without a migration; legacy component priors come from the current registry. No new model packages or external calls are required.

The live dashboard shows signal counts, rating coverage, recent reward trends and up to ten latest unrated outputs with links to review and rate them. Rewards are shown in execution order and may change when delayed ratings arrive. Actual actions are user-selected; logged recommendation scores are not action propensities. Live averages are descriptive and do not provide unbiased off-policy evaluation or prove improvement over the static policy. Ratings may be selectively missing, and context currently consists of preferences, budget and discovery-request length rather than file contents or semantic embeddings.

The simulation runs the same component learner on three artificial agents, comparing it with static ranking, uniform random selection and an expected-reward oracle. Choose stable performance or a quality/speed/reliability shift halfway through each run. All policies face the same generated tasks and outcomes; only the adaptive policy's selected outcomes update its models. The learner sees noisy ratings and outcomes, never the hidden expected rewards used for evaluation. Charts report mean expected reward and cumulative pseudo-regret (missed expected reward versus the best agent for each task), averaged over independent seeds. A paired Student-t interval summarizes the adaptive-minus-static difference across seeds; it is approximate, unavailable for one seed, and says nothing about real-world agent performance. JSON exports include controls, curves, per-seed metrics and total selections across all seeds.

The authenticated API contracts are available in `/docs` and defined in `backend/app/schemas/learning.py`:

- `GET /api/marketplace/learning` returns account-scoped observations, signal counts and pending feedback. `updates` still counts complete rewards; `signal_updates` distinguishes quality, speed and reliability training samples.
- `POST /api/marketplace/learning/simulate` accepts existing `episodes` (50–2,000), `seed`, `quality_weight`, `speed_weight` and `alpha`, plus `runs` (1–10, default 5), `scenario` (`stationary` or `drift`) and `half_life` (0–2,000; 0 disables forgetting, default 100). It never writes personal learning state, invokes agents, or spends credits. Results now aggregate across seeds; agent selection totals equal `episodes × runs` and `oracle` denotes expected optimal reward rather than hindsight realized outcomes.
- `POST /api/marketplace/executions/{run_id}/feedback` accepts an integer `rating` from 1 to 5. Repeating the same rating is idempotent; changing a submitted rating returns 409. Other accounts cannot read or rate the run.

Algorithm background: [Li et al., contextual LinUCB](https://arxiv.org/abs/1003.0146), [Russac et al., weighted linear bandits](https://arxiv.org/abs/1909.09146). The app's component model and bounded exploration rule are adaptations, not claims of those papers' regret guarantees.

## Docker development

Copy `backend/.env.example` to `backend/.env` if it does not exist, then run `docker compose up --build` from the repository root. The frontend is available at http://localhost:5173 and the backend at http://localhost:8000.

## Live GitHub sync (Windows, opt-in)

Run `start.bat --sync` to start the app and an additional GitHub sync window. If both servers are already running, run `sync.bat` separately. The watcher checks the `capstone` remote's `main` branch every 10 seconds and fast-forwards a clean local `main` checkout only. It never resets, stashes or pushes local changes. Keep the sync window open, and close it to stop syncing. Only enable this for a repository whose contributors you trust: incoming code is run by the local development servers.

Vite hot reload and Uvicorn reload pick up most source changes automatically. Refresh the browser if necessary. Dependency, environment or startup changes may require stopping the servers and watcher and rerunning `start.bat --sync`.

## Authentication

Registration requires a valid email, a nonblank full name and a password of at least eight characters (maximum 72 UTF-8 bytes). Email lookup is case-insensitive. JWT sessions expire after eight hours by default; protected endpoints require a valid session. Development automatically generates a persistent signing key in the ignored uploads directory if no strong key is configured. Existing sessions using a placeholder key will need to log in again. For public deployment set APP_ENV=production and a strong, unique SECRET_KEY; use HTTPS and add deployment-level rate limiting. The current browser session uses a persisted bearer token, not server-side refresh or revocation.

## OpenAI interpretation

Set `OPENAI_API_KEY` in the ignored `backend/.env` file and optionally set `OPENAI_MODEL=gpt-4.1-mini`. Restart the backend after changing this file. Never place the API key in frontend code, version control, or chat. Requests and the agent catalog are sent to OpenAI for structured interpretation; files are not sent for discovery. OpenAI usage may incur real API charges independently of the virtual wallet. Missing credentials, quota errors and network failures are surfaced without any keyword fallback. The orchestrator validates the returned capabilities and applies budget, quality and speed ranking locally. A vague request prompts clarification instead of selecting an arbitrary agent.

To test connectivity and model access locally on Windows, from the repository root run `cd backend` followed by `venv\\Scripts\\python.exe -m app.services.llm_interpreter`. The test checks that an ambiguous request produces a clarification; it does not display the API key. Automated CI uses mocked provider responses and needs no credentials.

Windows quick setup: run `setup-openai.bat` to enter a key privately, save it only in the ignored backend environment file, and perform a live model test. After success, restart the application with `start.bat --sync`. The setup does not commit or transmit the key anywhere except the configured OpenAI API request.

Run the live translation smoke test from backend: `venv\Scripts\python.exe -m app.services.translation_smoke_test`. It makes real OpenAI requests but does not spend virtual wallet credits.

## Expanded agent marketplace

40 registered agents include the original 28 local and LLM utilities plus 12 advanced workflows: Multi-Agent Researcher, DevPulse AI, Deep Research, AI System Architect, AI Teaching Team, AI Coding Team, UI/UX Feedback, AI Journalist, AI Meal Planner, Competitor Intelligence, SEO Audit and AI Meeting Agent. The advanced workflows preserve the same discovery, explicit approval, free-trial, virtual-credit and atomic billing behavior as every other marketplace agent.

Advanced agents use the existing server-only OpenAI configuration for typed structured synthesis. Their tools use bounded public sources such as GitHub, arXiv, Hugging Face, Hacker News, TheMealDB and public webpages. User-supplied URLs are limited to public HTTP(S) resources, checked against private/reserved addresses, restricted by content type and capped at 1 MB. Retrieved pages are treated as untrusted evidence. The coding team generates and reviews code but never executes it.

Optional server-only keys can improve live coverage without changing the basic capability: `SERPER_API_KEY`, `FIRECRAWL_API_KEY`, `SPOONACULAR_API_KEY`, and `GITHUB_TOKEN`. Their state and active public fallback appear in the agent API and registry. Add them only to ignored `backend/.env`; never put credentials in frontend code or commits. See `backend/.env.example`. Apache 2.0 attribution for the upstream workflow inspiration is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

The original utilities include local PDF/image tools, CSV cleanup/charting, table conversion, Python linting, QR generation, math, text statistics, document generation, unit conversion, pattern masking, ZIP tools, VADER sentiment, offline speech, OCR and local vision/audio models. Results support downloadable files and image/audio previews. OpenAI-powered agents use the existing backend API key.

Run `start.bat --sync` after updating to install the new standard requirements. OCR requires Tesseract with English language data (Windows installer or Linux package); offline speech uses Windows System.Speech or Linux eSpeak. BackgroundErase, AudioScript and ObjectVision require optional dependencies: `cd backend` then `venv\\Scripts\\python.exe -m pip install -r requirements-optional.txt`. These packages are large and models may download on first run. Agents requiring setup appear in the registry but are excluded from recommendations. YOLO/Ultralytics licensing needs review before commercial distribution. Local estimates are illustrative, not benchmark scores.

Utility operation parameters are editable on the execution page. PDF merge expects a ZIP of PDFs. Math supports arithmetic, elementary derivatives, polynomial integration and polynomial equations up to degree four. Image previews and download files are generated locally; registry cover photography is sourced from Pexels and each card links to the original photo.

## Guided orchestration

Confirm the interpreted tasks, select one agent and trial/paid mode for **every** task, then save root inputs and step options. The guided workflow runs one step per explicit approval, stores intermediate results and passes actual predecessor text into the dependent step. No provider calls or credits are used during selection or input configuration. Pause by returning to the orchestrator; saved workflows are listed there. Completed runs are idempotent and preserve Learning Lab feedback. The interpreter supports text-output dependencies (including PDF extraction into summary and PDF generation), plus typed single-artifact chains such as cleaning CSV then charting it, compressing a processed PDF, and image resizing then compression. Ambiguous multi-file or incompatible output connections are rejected. Root inputs are saved in the local database with the plan; avoid using sensitive data in shared demo accounts.

## Personal workspace

Signed-out visitors see the public landing page at `/`. Signed-in users see their personal workspace at the same URL, with actual guided workflows, Studio and Arena plans, and historical individual executions. History is private per account and uses lightweight metadata, not stored inputs or output files. Workflow progress and charged credits are computed from successful saved executions. Login defaults to the workspace unless a protected internal destination was requested.

### Typed Workflow Studio

Start with a blank workflow, choose the original data type, upload a file or paste text, and add compatible processing operations. The full catalog can be shown with incompatible and unavailable agents disabled. The Studio accepts text, PDF, CSV, table, image, audio, ZIP and generic files up to 10 MB; typed single-file and text outputs can feed later steps, and multiple text branches may be merged. Structured reports or ambiguous multiple files are terminal. Results include actual input size and SHA-256, measured engine latency and serialized output size; local algorithms may finish in milliseconds. Uploaded inputs are stored privately in the database. External agents require their configured providers.
