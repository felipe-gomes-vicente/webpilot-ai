> **Idioma:** [English](architecture.md) | **Português**

# WebPilot AI — Arquitetura

Este documento descreve a arquitetura implementada no **WebPilot AI** nas Fases 0 a 7.

## 1. Princípios de Design

- **Execução determinística, interpretação semântica:** o código Python valida entradas, aplica políticas de segurança, controla o Playwright e valida saídas com Pydantic. O LLM apenas planeja dentro dos limites do servidor e estrutura o conteúdo extraído.
- **Separação de responsabilidades:** rotas da API, serviços de orquestração, automação de navegador, agentes de IA, provedores de LLM, repositórios, exportação e worker ficam em módulos distintos.
- **Integrações substituíveis:** tanto a camada de LLM (`LLMProvider`) quanto a de persistência (`ExecutionRepository`) usam interfaces `Protocol` em Python para facilitar substituições futuras.
- **Sem frameworks desnecessários:** o pipeline de orquestração usa Python tipado e explícito, sem frameworks pesados de agentes.

## 2. Fluxo do Sistema

```mermaid
flowchart TD
    Client["Cliente / Dashboard React"] --> API["FastAPI (app/main.py)"]
    API --> Auth["Autenticação API Key (opcional X-API-Key)"]
    Auth --> Service["AutomationService"]
    Service --> Repo["ExecutionRepository (PostgreSQL / Memória)"]
    Service -->|síncrono ou fallback| Exec["Pipeline de Execução"]
    API -->|POST /automations/async + REDIS_URL| Queue["RedisTaskQueue (RPUSH / BLPOP)"]
    Queue --> Worker["Worker Standalone (app/workers/runner.py)"]
    Worker --> Exec

    subgraph Pipeline["Pipeline de Execução"]
        Sec["Camada de Segurança (app/core/security.py)"]
        Nav["Navigator + BrowserManager (Playwright Chromium)"]
        Parser["Page Parser (texto, livros, tabelas, link next)"]
        Planner["AIPlanner (ExtractionPlan limitado)"]
        Extractor["LLMExtractor (Pydantic + 1 tentativa de correção)"]
        Export["ExportService (JSON, CSV, XLSX)"]
    end

    Exec --> Sec --> Nav --> Parser --> Planner --> Extractor --> Export
    Export --> Repo
```

## 3. Organização dos Módulos

| Caminho | Responsabilidade |
|---|---|
| `app/main.py` | Criação da aplicação FastAPI, OpenAPI/Swagger e handlers padronizados de erro |
| `app/api/dependencies.py` | Injeção de dependências (`Settings`, repositório, provedor Gemini, fila Redis e `verify_api_key`) |
| `app/api/routes/health.py` | Endpoint `GET /api/v1/health` |
| `app/api/routes/automations.py` | `GET /`, `POST /`, `POST /async`, `GET /{id}`, `GET /{id}/export` |
| `app/api/routes/metrics.py` | Endpoint `GET /api/v1/metrics` com métricas operacionais e de qualidade |
| `app/core/config.py` | Configuração validada via variáveis de ambiente (`pydantic-settings`) |
| `app/core/security.py` | Validação de sintaxe/esquema de URL, allowlist de domínios, DNS e bloqueio de SSRF |
| `app/core/exceptions.py` | Exceções de domínio mapeadas para `ErrorCode` padronizados |
| `app/core/logging.py` | Logger estruturado em JSON (uma linha por evento) |
| `app/browser/browser_manager.py` | Context manager assíncrono para contextos isolados do Playwright Chromium |
| `app/browser/page_parser.py` | Extração de texto visível, truncamento, cards de livros demo, tabelas HTML e link `next` |
| `app/browser/navigator.py` | Navegação segura de uma ou múltiplas páginas com detecção de ciclos/duplicatas e revalidação de redirecionamentos |
| `app/providers/base.py` | Protocolo `LLMProvider` |
| `app/providers/gemini.py` | Adaptador `GeminiProvider` usando `google-genai` |
| `app/agents/planner.py` | `AIPlanner` gerando `ExtractionPlan` limitado pelo servidor |
| `app/agents/extractor.py` | `LLMExtractor` com tratamento de conteúdo não confiável, preservação de `null`, evidências e limite de retries |
| `app/services/automation_service.py` | Orquestra execuções síncronas, enfileiradas e em background |
| `app/services/export_service.py` | Gera e valida arquivos `JSON`, `CSV` e `XLSX` dentro de `EXPORT_DIR` |
| `app/services/metrics_service.py` | Agregação pura de taxa de sucesso, latência média/p95, cobertura de evidências e falhas por categoria |
| `app/models/` | `Base` SQLAlchemy 2.0 e `ExecutionRecordModel` (`automation_executions`) |
| `app/repositories/` | Protocolo `ExecutionRepository`, `InMemoryExecutionRepository` e `SqlAlchemyExecutionRepository` |
| `app/workers/queue.py` | `RedisTaskQueue` (`RPUSH`/`BLPOP`) com `QueuedJob` serializável |
| `app/workers/runner.py` | Processo worker assíncrono com encerramento seguro em `SIGINT`/`SIGTERM` |
| `alembic/` | Migrations de banco de dados (`0001_create_automation_executions.py`) |
| `frontend/` | Dashboard React 19 + Vite + TypeScript estrito consumindo `/api/v1` via proxy Vite |

## 4. Modos de Execução

1. **Desenvolvimento local (mínimo):** `DATABASE_URL` e `REDIS_URL` vazios → usa `InMemoryExecutionRepository` e `BackgroundTasks` do FastAPI.
2. **Local com persistência:** `DATABASE_URL` definido (PostgreSQL ou SQLite) → persiste execuções via SQLAlchemy e migrations Alembic.
3. **Stack completa no Docker Compose:** sobe quatro serviços endurecidos (portas vinculadas apenas a `127.0.0.1`, `no-new-privileges:true`):
   - `db` (`postgres:17-alpine`) com volume `pgdata` e healthcheck `pg_isready`
   - `redis` (`redis:7-alpine`) protegido com `--requirepass` (`REDIS_PASSWORD`) e healthcheck `redis-cli ping`
   - `api` (FastAPI + uvicorn, `init: true`, `shm_size: "1gb"`, cabeçalhos HTTP defensivos, semáforo `MAX_CONCURRENT_BROWSERS`, executa `alembic upgrade head` ao iniciar)
   - `worker` (mesma imagem rodando `python -m app.workers.runner`, compartilhando `db`, `redis` e `./exports`)

## 5. Padronização de Erros

Todas as falhas de domínio herdam de `WebPilotError` e expõem um `error_code` padronizado (`INVALID_URL`, `DOMAIN_NOT_ALLOWED`, `UNSAFE_DESTINATION`, `NAVIGATION_TIMEOUT`, `PAGE_NOT_AVAILABLE`, `CONTENT_TOO_LARGE`, `LLM_PROVIDER_ERROR`, `LLM_INVALID_OUTPUT`, `VALIDATION_ERROR`, `EXPORT_ERROR`, `UNAUTHORIZED`, `INTERNAL_ERROR`). Exceções não tratadas retornam um `500 INTERNAL_ERROR` genérico, sem stack traces ou segredos.

## 6. Estratégia de Testes

- **Testes unitários (`tests/unit/`):** segurança de URL/SSRF (incluindo sub-recursos e `API_KEY` em produção), mitigação de formula injection em CSV/XLSX (CWE-1236), parsing de texto/rating, helpers de paginação, schemas, planner, extractor, exportação, métricas e fila Redis (com cliente fake em memória).
- **Testes de integração (`tests/integration/`):** Chromium real com fixtures HTML locais (incluindo bloqueio de SSRF em sub-recursos/`<iframe>`/`fetch`), pipeline parse→plan→extract com mock de LLM, FastAPI `TestClient` (síncrono, assíncrono, enfileiramento Redis, autenticação, headers de segurança, semáforo de concorrência e métricas), `upgrade`/`downgrade` do Alembic e repositório SQLAlchemy em SQLite temporário.
- **Testes end-to-end (`tests/e2e/`):** marcados com `@pytest.mark.e2e`, executados contra o site de demonstração autorizado `https://books.toscrape.com/`.
- **Auditoria de dependências:** `pip-audit --skip-editable` automatizado no CI (`.github/workflows/ci.yml`), `requirements.lock` e `npm audit` com `frontend/package-lock.json`.
