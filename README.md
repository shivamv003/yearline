# Yearline · Year-in-Review Analyst

Yearline turns journals, calendar exports, expenses, activity logs and retrospectives into a review you can question. Open the evidence, challenge an interpretation, pin a version, plan the next four quarters and export a story from public material.

**Evaluator access** — Open [Yearline](https://yearline.onrender.com/) and select **Sign in**. The form displays and prefills the public demo credentials `demo@yearline.example` and `YearlineDemo`. Each browser receives an isolated review. The deployed app uses Gemini. Export your story before signing out, as signing out clears the session and its data.

**Two modes are available.** The default offline demo uses deterministic rules and requires no API key. Set `LLM_MODE=gemini` and a server-side API key for generative analysis, conversational reasoning and narrative writing. Both modes use the same sign-in page and enforce citations, capacity checks and privacy.

## Quick start

### Deploy with Gemini on Render

[Deploy Yearline to Render](https://render.com/deploy?repo=https://github.com/shivamv003/yearline) uses the free Docker service in `render.yaml`. Enter the Gemini key in Render's secret field. Keep it out of source control. The server accepts the exact Render HTTPS origin and sets secure session cookies. The `/healthz` endpoint reports the configured mode without calling Gemini.

The public service shares an in-memory limit of 60 Gemini call attempts per rolling hour across visitors. Restarts reset this counter. Set provider quotas to control costs. Free service SQLite storage is ephemeral and may be lost on spin-down, restart or redeploy. Use an external PostgreSQL database for durable sessions.

From the project root, with Docker Desktop or Docker Engine and Compose 2.24 or later, run

```sh
docker compose up --build
```

Open [Yearline](http://127.0.0.1:8000). Compose creates a local database volume. The first build downloads dependencies. Run `docker compose down` to stop. Use **Privacy → Delete all my data** to erase the current session.

### Run without Docker

Use Python 3.12, Node 24 and npm. On Windows PowerShell, run

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

On macOS or Linux, run

```sh
python3.12 -m venv .venv
. .venv/bin/activate
make install
make run
```

For frontend development, keep the API on port 8000 and run `npm --prefix frontend run dev` in a second terminal. The Vite proxy forwards API requests.

### Enable Gemini

Copy `.env.example` to `.env` in the project root. Set the mode and key, then restart the server or recreate the Compose service. Keep secrets out of frontend variables. The adapter uses the [Google Gen AI SDK structured output interface](https://ai.google.dev/gemini-api/docs/structured-output) and configurable [Gemini models](https://ai.google.dev/gemini-api/docs/models). Confirm model availability for your account.

| Variable | Default or purpose |
|---|---|
| LLM_MODE | fake or gemini |
| GEMINI_API_KEY | Required only for Gemini. Never stored in the browser. |
| GEMINI_FAST_MODEL | gemini-3.1-flash-lite for tagging and read-only routing |
| GEMINI_STRONG_MODEL | gemini-3.5-flash for insights, answers, revisions, planning and stories |
| DATABASE_URL | SQLite in the working directory, or /data in Compose. Supports postgresql+asyncpg URLs. |
| TOKEN_BUDGET | 250000 estimated token units per session |
| TTL_HOURS | 24 hours since the last saved change |
| REQUESTS_PER_MINUTE | 120 per IP and session |
| MAX_RECORDS | 2000 per session |
| ORIGINS | JSON array of allowed HTTP origins for the API and Vite |
| SECURE_COOKIE | false for local HTTP. Set true behind HTTPS. |

**Privacy scope** — In Gemini mode, personal analysis can send private excerpts to the model provider. A story only receives public material. Review the preview before sharing. Changing visibility or adding new records invalidates the previous analysis, including versions and chat. The session cookie is the only way back into a review. Keep the same browser and hostname.

## Two-minute demo

1. Choose **Load sample year** in a fresh session. Look for 45 entries from five files, including two private records. Open **Privacy** to inspect or search entries. Close it without changing the sample.
2. Choose **Analyze my year**. Expand monthly activity and the first finding’s evidence. March has 14 calendar hours. July has no dated evidence. A single-source blind spot shows **Thin evidence**.
3. Choose **Ask** and select **Which months drained me most, and why?** In the offline demo March has three low-energy mentions and September has two. Expand the source notes. Try **What about July?** for an explicit gap.
4. Return to **Insights → Challenge or refine** on the first pattern. Enter “Travel with the client made March harder.” Leave the revision private, inspect version history, and pin your preferred reading. The note remains user context.
5. Choose **Plan → Generate plan**. Adjust it with “Fewer goals, protect March”. Check the four milestones and the source insight. The demo returns one goal with no March milestone.
6. Choose **Story**, check the omission counts, select a tone and generate. Copy the share preview or download Markdown and HTML. Neither export should contain the private markers Marlowe or OrchidVault.
7. Delete the sample under **Privacy** when finished. Use a fresh session before uploading a separate year.

## How it works

```mermaid
flowchart LR
  React --> API[FastAPI]
  API --> Parse[Parsers and normalization]
  Parse --> Store[(Session repository)]
  Store --> Tags[Visibility-separated tagging]
  Tags --> Metrics[pandas aggregates and retrieval]
  Metrics --> Model[Gemini or offline provider]
  Model --> Gate[Citation checks and confidence caps]
  Gate --> Ask[Q&A and version history]
  Ask --> Plan[Capacity-checked plan]
  Store --> Public[Public evidence view]
  Gate --> Public
  Public --> Story[Story generation]
  Story --> Scan[Leak scanner]
  Scan --> Export[Markdown or HTML]
```

### How this meets the evaluation criteria

| Area | Evidence |
|---|---|
| Problem alignment | A single review connects evidence, questions, challenges, selected versions, plans and exports. See the [acceptance report](docs/evaluation-mapping.md). |
| Code quality | Typed domain models, injected repository and model interfaces, prompt files, strict TypeScript, Ruff, mypy and ESLint. See [architecture](docs/architecture.md). |
| Security | Session isolation, upload limits, privacy filtering before generation, post-generation checks, escaping and deletion. See [threat model](docs/threat-model.md). |
| Efficiency | Cached labels and monthly summaries, bounded excerpt packing, concurrent batches, lazy pages, paginated sources and debounced search. |
| Testing and accessibility | Parser, golden sample, API, security, mocked SDK, keyboard, semantic-control and axe tests. Native buttons, explicit labels, focus outlines, skip link and a modal dialog. |

### Verification

With the virtual environment active, run `make lint`, `make test` and `make build`. Without Make, run the following commands in their respective folders.

```sh
cd backend
python -m ruff check app tests
python -m ruff format --check app tests
python -m mypy --strict app tests
python -m pytest -q --cov=app --cov-fail-under=80
cd ../frontend
npm run lint
npm test
npm run build
```

With the offline server running, `python scripts/smoke.py` from the project root exercises a new sample-only session and removes that session. CI runs code checks, dependency audits and a separate Compose smoke test.

See the [model boundary decision](docs/adr/0001-model-boundaries.md) and [public generation decision](docs/adr/0002-sharing.md) for tradeoffs. The offline heuristics, calendar recurrence limitations, capacity assumptions, token estimates and deployment scope are documented in [architecture](docs/architecture.md).
