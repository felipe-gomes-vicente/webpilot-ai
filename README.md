# WebPilot AI

AI-powered web automation and structured data extraction using Python, Playwright, FastAPI and Gemini.

> **Current status:** Phase 0 through Phase 7 completed (including Redis + worker) on the `developer` branch.

## Overview

WebPilot AI combines deterministic browser automation (Playwright + Chromium) with strict URL security controls (allowlist and SSRF protection) to capture structured page content safely.

## Live Demo

![WebPilot AI Promo Demo](docs/assets/webpilot-promo.gif)

### Full-resolution video (`1280×720`, H.264)

<video src="https://raw.githubusercontent.com/felipe-gomes-vicente/webpilot-ai/main/docs/assets/webpilot-promo.mp4" controls width="100%"></video>

[Open `webpilot-promo.mp4` directly](https://raw.githubusercontent.com/felipe-gomes-vicente/webpilot-ai/main/docs/assets/webpilot-promo.mp4)

## Implemented Features (Phase 0 – Phase 7.6)

- Project setup with `pyproject.toml`, virtual environment, `ruff` (linting/formatting), and `pytest`.
- Environment configuration via `pydantic-settings` and `.env.example`.
- Standardized error categories (`INVALID_URL`, `DOMAIN_NOT_ALLOWED`, `UNSAFE_DESTINATION`, `NAVIGATION_TIMEOUT`, `PAGE_NOT_AVAILABLE`, `CONTENT_TOO_LARGE`, `LLM_PROVIDER_ERROR`, `LLM_INVALID_OUTPUT`, `VALIDATION_ERROR`, `EXPORT_ERROR`, `UNAUTHORIZED`, `INTERNAL_ERROR`).
- Structured JSON logging helper (without exposing secrets).
- Security layer:
  - Allows only `http` and `https` schemes and rejects embedded credentials.
  - Enforces a server-side domain allowlist (`ALLOWED_DOMAINS`) on all frame navigations.
  - Blocks `localhost`, loopback, private, link-local, multicast, reserved, unspecified, and cloud metadata IP addresses across **all** Playwright outbound requests (including `fetch`/XHR, images, scripts, and `<iframe>`).
  - Limits concurrent Chromium instances via `asyncio.Semaphore` (`MAX_CONCURRENT_BROWSERS`) and sets defensive HTTP headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` on `/api/*`).
- `BrowserManager` async context manager with isolated Chromium contexts (no persistent cookies/storage, downloads disabled) and guaranteed cleanup.
- `page_parser` for visible text extraction (removing `script`, `style`, and `noscript`), explicit content truncation, deterministic demo book list extraction (`books.toscrape.com`), and generic HTML table extraction.
- AI extraction layer (Phase 2):
  - Swappable `LLMProvider` protocol (`app/providers/base.py`).
  - `GeminiProvider` adapter using the official `google-genai` SDK with timeout handling.
  - `AIPlanner` producing validated, security-bounded `ExtractionPlan` objects (clamping `max_pages` to server limits).
  - `LLMExtractor` treating page content and instructions as untrusted data, preserving missing fields as `null`, keeping textual `evidence` and provenance, validating with Pydantic, and retrying at most once on invalid JSON/schema errors.
- REST API backend (Phase 3):
  - FastAPI application (`app/main.py`) with automatic OpenAPI/Swagger (`/docs`, `/openapi.json`).
  - `GET /` — API metadata and documentation links.
  - `GET /api/v1/health` — health check endpoint.
  - `GET /api/v1/automations?limit=50` — lists recent executions (most recent first) for dashboard and history views.
  - `POST /api/v1/automations` — validates input, runs navigation + planning + extraction synchronously, stores execution record, and returns structured JSON.
  - `POST /api/v1/automations/async` — enqueues execution in Redis (when `REDIS_URL` is configured) or falls back to FastAPI `BackgroundTasks`, returning `202 Accepted` with `status: "queued"` for polling.
  - `GET /api/v1/automations/{execution_id}` — retrieves execution status, metadata, and extracted items.
  - `GET /api/v1/automations/{execution_id}/export?format=json|csv|xlsx` — downloads validated export files safely from `EXPORT_DIR`.
  - Standardized error responses without exposing stack traces or secrets.
  - Repository abstraction (`ExecutionRepository`) with `InMemoryExecutionRepository` fallback when `DATABASE_URL` is unset.
- Export service (Phase 4):
  - Generates validated `JSON`, `CSV`, and `XLSX` files (`openpyxl`) scoped to `execution_id`.
  - Enforces safe filenames, prevents path traversal outside `EXPORT_DIR`, and neutralizes CSV/XLSX formula injection (CWE-1236).
- Persistence & quality (Phase 5):
  - SQLAlchemy 2.0 ORM model (`automation_executions`) and `SqlAlchemyExecutionRepository` supporting PostgreSQL (`postgresql+psycopg://...`) and SQLite (for local tests).
  - Alembic migrations (`alembic/versions/0001_create_automation_executions.py`).
  - Integration tests covering Alembic `upgrade`/`downgrade` and repository persistence.
- Docker & CI/CD (Phase 6):
  - `Dockerfile` (Python 3.14-slim + Playwright Chromium + non-root user) and `.dockerignore`.
  - `docker-compose.yml` running PostgreSQL 17, authenticated Redis 7 (`--requirepass`), FastAPI, and a dedicated worker bound to `127.0.0.1` with healthchecks, `init: true`, `shm_size: "1gb"`, `no-new-privileges:true`, and persistent volumes.
  - GitHub Actions workflow (`.github/workflows/ci.yml` with `permissions: contents: read`) running `pip-audit`, `ruff` checks, and offline `pytest` suite, backed by `requirements.lock`.
- Pagination & multi-page extraction (Phase 7.1):
  - Detects explicit `next` links in the DOM (`a[rel="next"]`, `li.next a`, `a.next`, or text `next`/`next page`/`próxima`).
  - Revalidates every discovered `next_url` against `ALLOWED_DOMAINS` and SSRF rules.
  - Enforces `max_pages` (capped by `MAX_PAGES_PER_EXECUTION`), detects duplicate URLs/cycles, and detects repeated page content via SHA-256 hash.
- Web dashboard (Phase 7.3):
  - Modern dark-mode SPA in `frontend/` built with React 19, Vite, and strict TypeScript.
  - Live API health status, KPI stat cards (executions, success rate, items extracted, average duration), preset chips, tag-based fields input, output format toggles, adaptive live polling (`2.5s` while active / `15s` idle), filterable/searchable history table, toast notifications, and slide-over execution drawer with safe `http(s)`-only source links, provenance evidence indicators, and authenticated JSON/CSV/XLSX downloads (`fetch` + `Blob`).
  - Vite proxy (`/api`, `/docs`, `/openapi.json`) to FastAPI (`http://127.0.0.1:8000`) requiring zero CORS exposure or hardcoded production URLs.
- API key authentication (Phase 7.4):
  - Optional `X-API-Key` protection enforced with constant-time comparison (`hmac.compare_digest`) when `API_KEY` is configured in `.env`.
  - Protects all `/api/v1/automations*` endpoints (returning standardized `401 UNAUTHORIZED`); keeps `/`, `/api/v1/health`, and OpenAPI docs accessible.
  - Integrated into Swagger UI (`APIKeyHeader`) and optionally configurable in the dashboard topbar (`sessionStorage` only).
- Metrics & observability (Phase 7.5):
  - `GET /api/v1/metrics` — returns execution counts by status, success rate, average and p95 latency (ms), total/average items extracted, evidence coverage percentage, and failures grouped by error category. Protected by `verify_api_key` when `API_KEY` is configured.
- Redis queue & dedicated worker (Phase 7.6):
  - Lightweight FIFO queue (`app/workers/queue.py`) using `RPUSH`/`BLPOP` via the official `redis` client.
  - Standalone worker (`python -m app.workers.runner`) running in its own Docker Compose service (`worker`), with graceful `SIGINT`/`SIGTERM` shutdown.
  - When `REDIS_URL` is configured, `POST /api/v1/automations/async` enqueues jobs for the worker; when empty, it falls back to FastAPI `BackgroundTasks`.
- Unit, integration (local HTML fixture, mocked LLM, and FastAPI `TestClient`), and E2E (`books.toscrape.com`) tests.

## Requirements (Linux Mint)

- Python 3.14+ (tested on Python 3.14.3, Linux Mint 22.3)
- Node.js 20+ and npm (tested on Node v24.11.1 / npm 11.6.2) for the `frontend/` dashboard
- `venv` module (`python3-venv`)
- Internet access for installing packages, Chromium, and running the optional E2E test against `https://books.toscrape.com/`

## Setup & Installation

```bash
# Clone the repository (if not already present) and switch to developer branch
git checkout developer

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install project and dev dependencies
pip install -e ".[dev]"

# Install Playwright Chromium browser
playwright install chromium

# Copy environment template
cp .env.example .env
```

> If Chromium reports missing OS libraries on a fresh Linux Mint installation, run:
> ```bash
> playwright install-deps chromium
> ```

## Configuration

Variables in `.env` (defaults shown in `.env.example`):

| Variable | Description | Default |
|---|---|---|
| `APP_ENV` | Application environment (`development` or `production`) | `development` |
| `API_KEY` | Protects `/api/v1/automations*` and `/api/v1/metrics` via `X-API-Key` (**required** in `production`) | *(empty)* |
| `GEMINI_API_KEY` | Google Gemini API key (required for `scripts/demo_extract.py`) | *(empty)* |
| `GEMINI_MODEL` | Gemini model name | `gemini-2.5-flash` |
| `LLM_TIMEOUT_SECONDS` | Timeout for LLM requests | `30` |
| `LLM_MAX_CORRECTION_RETRIES` | Max retries on invalid LLM output | `1` |
| `POSTGRES_DB` | PostgreSQL database name (required by `docker-compose.yml`) | *(required in `.env`)* |
| `POSTGRES_USER` | PostgreSQL username (required by `docker-compose.yml`) | *(required in `.env`)* |
| `POSTGRES_PASSWORD` | PostgreSQL password (required by `docker-compose.yml`) | *(required in `.env`)* |
| `DATABASE_URL` | SQLAlchemy DB URL (e.g. `postgresql+psycopg://<USER>:<PASSWORD>@localhost:5432/webpilot`). Empty uses in-memory storage. | *(empty)* |
| `REDIS_PASSWORD` | Redis password (required by `docker-compose.yml` for `--requirepass`) | *(required in `.env`)* |
| `REDIS_URL` | Redis URL for distributed async queue (e.g. `redis://:<PASSWORD>@localhost:6379/0`). Empty uses in-process `BackgroundTasks`. | *(empty)* |
| `REDIS_QUEUE_NAME` | Redis list key for queued automation jobs | `webpilot:automations` |
| `BROWSER_NAME` | Browser engine (`chromium` only in MVP) | `chromium` |
| `BROWSER_HEADLESS` | Run browser in headless mode | `true` |
| `BROWSER_TIMEOUT_MS` | Navigation timeout in milliseconds | `30000` |
| `MAX_CONCURRENT_BROWSERS` | Max concurrent Chromium instances (`asyncio.Semaphore`) | `3` |
| `MAX_CONTENT_CHARS` | Maximum visible text length captured | `30000` |
| `ALLOWED_DOMAINS` | Comma-separated domain allowlist | `books.toscrape.com` |
| `LOG_LEVEL` | Logging level | `INFO` |

## Usage

Run the Phase 1 demo script against the authorized demo site:

```bash
.venv/bin/python scripts/demo_navigate.py https://books.toscrape.com/
```

Apply database migrations (when `DATABASE_URL` is configured):

```bash
.venv/bin/alembic upgrade head
```

Run the FastAPI server locally:

```bash
.venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Then open Swagger UI at `http://127.0.0.1:8000/docs`.

### Running with Docker Compose (PostgreSQL + Redis + API + Worker)

```bash
# Copy environment template and set POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, REDIS_PASSWORD
# (plus GEMINI_API_KEY if using AI extraction and optional API_KEY)
cp .env.example .env

# Build and start all services (runs Alembic migrations automatically)
docker compose up -d --build

# Check service health and follow worker logs
docker compose ps
docker compose logs -f worker

# Stop containers (add -v to remove database volume)
docker compose down
```

Then open Swagger UI at `http://127.0.0.1:8000/docs`.

### Running the Web Dashboard (React + Vite)

With the FastAPI backend running on port `8000` (locally or via Docker Compose):

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` in your browser. To type-check and build for production:

```bash
cd frontend
npm run build
```

## Running Tests & Lint

```bash
# Lint and format check
.venv/bin/ruff check .
.venv/bin/ruff format --check .

# Unit and local integration tests (no internet required)
.venv/bin/pytest -m "not e2e"

# End-to-end test against https://books.toscrape.com/
.venv/bin/pytest -m e2e

# Dependency vulnerability audits
.venv/bin/pip-audit --skip-editable
cd frontend && npm audit
```

## Documentation

- Architecture: [English](docs/architecture.md) · [Português](docs/architecture.pt-BR.md)
- Security & responsible use: [English](docs/security.md) · [Português](docs/security.pt-BR.md)

## Security & Limitations

- Only read-only navigation to explicitly allowed HTTP/HTTPS domains is permitted.
- Private/internal IPs, loopback, link-local, and cloud metadata endpoints are blocked.
- Does not bypass CAPTCHAs, paywalls, authentication, or anti-bot mechanisms.
- When `DATABASE_URL` is empty, executions are stored in memory and reset on server restart.
- No Gemini API key or running PostgreSQL instance is required to run unit or local integration tests.

## Roadmap

- **Phase 0:** Preparation & environment setup *(done)*
- **Phase 1:** Browser automation with Playwright & URL security *(done)*
- **Phase 2:** AI extraction (Gemini, AI Planner, LLM Extractor, Pydantic schemas) *(done)*
- **Phase 3:** REST API backend (FastAPI, OpenAPI/Swagger) *(done)*
- **Phase 4:** Export service (JSON, CSV, XLSX) *(done)*
- **Phase 5:** Persistence & quality (PostgreSQL, SQLAlchemy, Alembic) *(done)*
- **Phase 6:** Docker & CI/CD *(done)*
- **Phase 7:** Evolutions — pagination, async execution, React + Vite + TypeScript dashboard, API key authentication, metrics endpoint, and Redis + worker *(done)*
