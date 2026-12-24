# WebPilot AI

AI-powered web automation and structured data extraction using Python, Playwright, FastAPI and Gemini.

> **Current status:** Phase 0 through Phase 6 completed on the `developer` branch. Evolution features (pagination, async queues, dashboard) are planned for Phase 7.

## Overview

WebPilot AI combines deterministic browser automation (Playwright + Chromium) with strict URL security controls (allowlist and SSRF protection) to capture structured page content safely.

## Implemented Features (Phase 0 – Phase 6)

- Project setup with `pyproject.toml`, virtual environment, `ruff` (linting/formatting), and `pytest`.
- Environment configuration via `pydantic-settings` and `.env.example`.
- Standardized error categories (`INVALID_URL`, `DOMAIN_NOT_ALLOWED`, `UNSAFE_DESTINATION`, `NAVIGATION_TIMEOUT`, `PAGE_NOT_AVAILABLE`, `LLM_PROVIDER_ERROR`, `LLM_INVALID_OUTPUT`, `VALIDATION_ERROR`).
- Structured JSON logging helper (without exposing secrets).
- Security layer:
  - Allows only `http` and `https` schemes.
  - Rejects embedded credentials in URLs.
  - Enforces a configurable domain allowlist (`ALLOWED_DOMAINS`).
  - Blocks `localhost`, loopback, private, link-local, multicast, reserved, unspecified, and cloud metadata IP addresses.
  - Validates DNS resolution before navigation and revalidates destinations after redirects/navigation requests.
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
  - `POST /api/v1/automations` — validates input, runs navigation + planning + extraction, stores execution record, and returns structured JSON.
  - `GET /api/v1/automations/{execution_id}` — retrieves execution status, metadata, and extracted items.
  - `GET /api/v1/automations/{execution_id}/export?format=json|csv|xlsx` — downloads validated export files safely from `EXPORT_DIR`.
  - Standardized error responses without exposing stack traces or secrets.
  - Repository abstraction (`ExecutionRepository`) with `InMemoryExecutionRepository` fallback when `DATABASE_URL` is unset.
- Export service (Phase 4):
  - Generates validated `JSON`, `CSV`, and `XLSX` files (`openpyxl`) scoped to `execution_id`.
  - Enforces safe filenames and prevents path traversal outside `EXPORT_DIR`.
- Persistence & quality (Phase 5):
  - SQLAlchemy 2.0 ORM model (`automation_executions`) and `SqlAlchemyExecutionRepository` supporting PostgreSQL (`postgresql+psycopg://...`) and SQLite (for local tests).
  - Alembic migrations (`alembic/versions/0001_create_automation_executions.py`).
  - Integration tests covering Alembic `upgrade`/`downgrade` and repository persistence.
- Docker & CI/CD (Phase 6):
  - `Dockerfile` (Python 3.14-slim + Playwright Chromium + non-root user) and `.dockerignore`.
  - `docker-compose.yml` running FastAPI + PostgreSQL 17 with healthchecks and persistent volumes.
  - GitHub Actions workflow (`.github/workflows/ci.yml`) running `ruff` checks and offline `pytest` suite.
- Unit, integration (local HTML fixture, mocked LLM, and FastAPI `TestClient`), and E2E (`books.toscrape.com`) tests.

## Requirements (Linux Mint)

- Python 3.14+ (tested on Python 3.14.3, Linux Mint 22.3)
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
| `APP_ENV` | Application environment | `development` |
| `GEMINI_API_KEY` | Google Gemini API key (required for `scripts/demo_extract.py`) | *(empty)* |
| `GEMINI_MODEL` | Gemini model name | `gemini-2.5-flash` |
| `LLM_TIMEOUT_SECONDS` | Timeout for LLM requests | `30` |
| `LLM_MAX_CORRECTION_RETRIES` | Max retries on invalid LLM output | `1` |
| `DATABASE_URL` | SQLAlchemy DB URL (e.g. `postgresql+psycopg://user:pass@localhost:5432/webpilot`). Empty uses in-memory storage. | *(empty)* |
| `BROWSER_NAME` | Browser engine (`chromium` only in MVP) | `chromium` |
| `BROWSER_HEADLESS` | Run browser in headless mode | `true` |
| `BROWSER_TIMEOUT_MS` | Navigation timeout in milliseconds | `30000` |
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

### Running with Docker Compose (API + PostgreSQL)

```bash
# Copy environment template and configure GEMINI_API_KEY if using AI extraction
cp .env.example .env

# Build and start PostgreSQL + FastAPI (runs Alembic migrations automatically)
docker compose up --build

# Stop containers (add -v to remove database volume)
docker compose down
```

Then open Swagger UI at `http://127.0.0.1:8000/docs`.

## Running Tests & Lint

```bash
# Lint and format check
.venv/bin/ruff check .
.venv/bin/ruff format --check .

# Unit and local integration tests (no internet required)
.venv/bin/pytest -m "not e2e"

# End-to-end test against https://books.toscrape.com/
.venv/bin/pytest -m e2e
```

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
- **Phase 7:** Evolutions (pagination, async queues, React dashboard)
