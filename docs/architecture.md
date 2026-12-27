> **Language:** **English** | [Português](architecture.pt-BR.md)

# WebPilot AI — Architecture

This document describes the implemented architecture of **WebPilot AI** across Phases 0–7.

## 1. Design Principles

- **Deterministic execution, semantic interpretation:** Python code validates inputs, enforces security policies, drives Playwright, and validates outputs with Pydantic. The LLM only plans within server bounds and structures extracted content.
- **Separation of concerns:** API routes, orchestration services, browser automation, AI agents, LLM providers, repositories, export logic, and background workers live in separate modules.
- **Swappable integrations:** Both the LLM layer (`LLMProvider`) and persistence layer (`ExecutionRepository`) use Python `Protocol` interfaces so implementations can be replaced cleanly.
- **Zero unnecessary frameworks:** The orchestration pipeline uses plain, typed Python instead of heavy agent frameworks.

## 2. System Flow

```mermaid
flowchart TD
    Client["Client / React Dashboard"] --> API["FastAPI (app/main.py)"]
    API --> Auth["API Key Auth (optional X-API-Key)"]
    Auth --> Service["AutomationService"]
    Service --> Repo["ExecutionRepository (PostgreSQL / In-Memory)"]
    Service -->|sync or fallback| Exec["Execution Pipeline"]
    API -->|POST /automations/async + REDIS_URL| Queue["RedisTaskQueue (RPUSH / BLPOP)"]
    Queue --> Worker["Standalone Worker (app/workers/runner.py)"]
    Worker --> Exec

    subgraph Pipeline["Execution Pipeline"]
        Sec["Security Layer (app/core/security.py)"]
        Nav["Navigator + BrowserManager (Playwright Chromium)"]
        Parser["Page Parser (text, books, tables, next link)"]
        Planner["AIPlanner (bounded ExtractionPlan)"]
        Extractor["LLMExtractor (Pydantic + 1 correction retry)"]
        Export["ExportService (JSON, CSV, XLSX)"]
    end

    Exec --> Sec --> Nav --> Parser --> Planner --> Extractor --> Export
    Export --> Repo
```

## 3. Module Layout

| Path | Responsibility |
|---|---|
| `app/main.py` | FastAPI app factory, OpenAPI/Swagger, standardized exception handlers |
| `app/api/dependencies.py` | Dependency injection (`Settings`, repository, Gemini provider, Redis queue, `verify_api_key`) |
| `app/api/routes/health.py` | `GET /api/v1/health` liveness check |
| `app/api/routes/automations.py` | `GET /`, `POST /`, `POST /async`, `GET /{id}`, `GET /{id}/export` |
| `app/api/routes/metrics.py` | `GET /api/v1/metrics` operational & quality metrics |
| `app/core/config.py` | Validated environment configuration (`pydantic-settings`) |
| `app/core/security.py` | URL syntax/scheme checks, domain allowlist, DNS resolution, SSRF blocking |
| `app/core/exceptions.py` | Domain exceptions mapped to standardized `ErrorCode` values |
| `app/core/logging.py` | Single-line structured JSON logger |
| `app/browser/browser_manager.py` | Async context manager for isolated Playwright Chromium contexts |
| `app/browser/page_parser.py` | Visible text extraction, truncation, demo book cards, HTML tables, `next` link detection |
| `app/browser/navigator.py` | Safe single- and multi-page navigation with cycle/duplicate detection and redirect revalidation |
| `app/providers/base.py` | `LLMProvider` protocol |
| `app/providers/gemini.py` | `GeminiProvider` adapter using `google-genai` |
| `app/agents/planner.py` | `AIPlanner` producing bounded `ExtractionPlan` |
| `app/agents/extractor.py` | `LLMExtractor` with untrusted-data prompting, `null` preservation, evidence, and retry limit |
| `app/services/automation_service.py` | Orchestrates sync, queued, and background execution lifecycles |
| `app/services/export_service.py` | Writes and validates `JSON`, `CSV`, and `XLSX` files inside `EXPORT_DIR` |
| `app/services/metrics_service.py` | Pure aggregation for success rate, avg/p95 latency, evidence coverage, failures by category |
| `app/models/` | SQLAlchemy 2.0 `Base` and `ExecutionRecordModel` (`automation_executions`) |
| `app/repositories/` | `ExecutionRepository` protocol, `InMemoryExecutionRepository`, `SqlAlchemyExecutionRepository` |
| `app/workers/queue.py` | `RedisTaskQueue` (`RPUSH`/`BLPOP`) with serializable `QueuedJob` |
| `app/workers/runner.py` | Standalone async worker process with graceful `SIGINT`/`SIGTERM` shutdown |
| `alembic/` | Database migrations (`0001_create_automation_executions.py`) |
| `frontend/` | React 19 + Vite + strict TypeScript dashboard consuming `/api/v1` via Vite proxy |

## 4. Runtime Modes

1. **Local development (minimal):** `DATABASE_URL` and `REDIS_URL` empty → uses `InMemoryExecutionRepository` and FastAPI `BackgroundTasks`.
2. **Local with persistence:** `DATABASE_URL` set (PostgreSQL or SQLite) → persists executions via SQLAlchemy and Alembic migrations.
3. **Full Docker Compose stack:** Runs four hardened services (ports bound exclusively to `127.0.0.1`, `no-new-privileges:true`):
   - `db` (`postgres:17-alpine`) with `pgdata` volume and `pg_isready` healthcheck
   - `redis` (`redis:7-alpine`) protected with `--requirepass` (`REDIS_PASSWORD`) and `redis-cli ping` healthcheck
   - `api` (FastAPI + uvicorn, `init: true`, `shm_size: "1gb"`, defensive HTTP headers, `MAX_CONCURRENT_BROWSERS` semaphore, runs `alembic upgrade head` on startup)
   - `worker` (same image running `python -m app.workers.runner`, sharing `db`, `redis`, and `./exports`)

## 5. Error Standardization

All domain failures inherit from `WebPilotError` and expose a standardized `error_code` (`INVALID_URL`, `DOMAIN_NOT_ALLOWED`, `UNSAFE_DESTINATION`, `NAVIGATION_TIMEOUT`, `PAGE_NOT_AVAILABLE`, `CONTENT_TOO_LARGE`, `LLM_PROVIDER_ERROR`, `LLM_INVALID_OUTPUT`, `VALIDATION_ERROR`, `EXPORT_ERROR`, `UNAUTHORIZED`, `INTERNAL_ERROR`). Unhandled exceptions return a generic `500 INTERNAL_ERROR` without stack traces or secrets.

## 6. Testing Strategy

- **Unit tests (`tests/unit/`):** URL security/SSRF (including sub-resources and production `API_KEY`), spreadsheet formula neutralization (CWE-1236), text/rating parsing, pagination helpers, schemas, planner, extractor, export service, metrics, and Redis queue (with in-memory fake client).
- **Integration tests (`tests/integration/`):** Real Chromium against local HTML fixtures (including blocking in-page sub-resource/`<iframe>`/`fetch` SSRF), parse→plan→extract pipeline with mocked LLM, FastAPI `TestClient` (sync, async, Redis enqueue, auth, security headers, concurrency semaphore, metrics), Alembic `upgrade`/`downgrade`, and SQLAlchemy repository persistence on temporary SQLite.
- **End-to-end tests (`tests/e2e/`):** Marked `@pytest.mark.e2e`, executed against the authorized demo site `https://books.toscrape.com/`.
- **Supply-chain checks:** Automated `pip-audit --skip-editable` in CI (`.github/workflows/ci.yml`), `requirements.lock`, and `npm audit` with `frontend/package-lock.json`.
