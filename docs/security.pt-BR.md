> **Idioma:** [English](security.md) | **Português**

# WebPilot AI — Segurança e Uso Responsável

Este documento resume os controles de segurança e limites implementados no **WebPilot AI**.

## 1. Modelo de Ameaças

Como o WebPilot AI acessa URLs fornecidas pelo usuário e envia conteúdo externo para um modelo de linguagem, os principais riscos são:

1. **SSRF (Server-Side Request Forgery) e DNS rebinding** contra serviços internos, loopback ou endpoints de metadata em nuvem.
2. **Prompt injection** embutido no conteúdo da página ou nas instruções do usuário.
3. **Path traversal** ao gravar ou baixar arquivos exportados.
4. **Vazamento de segredos** no Git, em logs ou em respostas de erro da API.
5. **Acesso não autorizado à API** quando exposta além de localhost.

## 2. Controles Implementados

### 2.1 Validação de URL e Proteção contra SSRF (`app/core/security.py`)

Antes de iniciar qualquer navegação e em **toda** requisição de rede interceptada pelo Playwright (`page.route("**/*")`):

- **Apenas esquemas permitidos:** somente `http` e `https` fazem requisições de rede (`file:`, `ftp:`, `javascript:`, etc. são rejeitados com `INVALID_URL`; sub-recursos locais `data:`/`blob:` são permitidos com segurança).
- **Proteção SSRF em sub-recursos e iframes:** todos os sub-recursos (`fetch`, `XHR`, `<img>`, `<script>`, folhas de estilo) e navegações em `<iframe>` passam pela validação de hostnames bloqueados, faixas de IP privadas/loopback/metadata e resolução DNS (impedindo SSRF interno contra Redis ou PostgreSQL). Navegações de frame exigem adicionalmente domínio em `ALLOWED_DOMAINS`.
- **Sem credenciais embutidas:** URLs com `username` ou `password` são rejeitadas.
- **Hostnames bloqueados:** `localhost`, `metadata.google.internal` e `metadata.goog` são sempre bloqueados (`UNSAFE_DESTINATION`).
- **Faixas de IP bloqueadas:** loopback, redes privadas (RFC 1918 / RFC 4193), link-local, multicast, reservadas, não especificadas, IPv6 mapeado para IPv4 (ex.: `::ffff:127.0.0.1`) e IPs de metadata cloud (`169.254.169.254`, `100.100.100.200`).
- **Allowlist no servidor:** apenas domínios exatos ou subdomínios listados em `ALLOWED_DOMAINS` (configurado no servidor, nunca controlado pelo cliente) são permitidos (`DOMAIN_NOT_ALLOWED`).
- **Verificação de DNS:** todos os endereços A/AAAA resolvidos precisam ser IPs públicos.
- **Revalidação de redirecionamentos e paginação:** a URL final e cada link `next` encontrado na paginação são revalidados com `validate_url`. Links bloqueados encerram a paginação com segurança.

### 2.2 Isolamento do Navegador (`app/browser/browser_manager.py`)

- Executa Chromium em modo headless em contextos isolados (`new_context`).
- Não persiste cookies, sessões ou local storage entre execuções.
- `ignore_https_errors=False` (validação TLS estrita).
- `accept_downloads=False`.
- Timeouts estritos de navegação (`BROWSER_TIMEOUT_MS`, limitado por `MAX_EXECUTION_SECONDS`).
- Limite global de concorrência (`MAX_CONCURRENT_BROWSERS`, via `asyncio.Semaphore`) contra exaustão de RAM/CPU.
- Encerramento garantido de recursos (`try`/`finally` e async context manager).
- No Docker (`Dockerfile` e `docker-compose.yml`), `api` e `worker` rodam com usuário não-root (`appuser`), `init: true`, `shm_size: "1gb"` e `no-new-privileges:true`.

### 2.3 Prompt Injection e Limites da IA (`app/agents/`)

- Tanto a instrução do usuário quanto o conteúdo da página são serializados como JSON explicitamente rotulado como **dados não confiáveis**.
- Instruções de sistema proíbem sobrescrever políticas, expor segredos ou emitir comandos.
- O LLM **não tem acesso direto** ao shell, sistema de arquivos, banco de dados ou navegador.
- `ExtractionPlan` usa `extra="forbid"` e limita `max_pages` ao valor de `MAX_PAGES_PER_EXECUTION` do servidor.
- `LLMExtractor` valida toda saída com Pydantic (`extra="forbid"`), preenche campos ausentes com `null` sem inventar valores, registra `evidence` textual e permite no máximo `LLM_MAX_CORRECTION_RETRIES` (padrão `1`) tentativa de correção.

### 2.4 Segurança na Exportação (`app/services/export_service.py`)

- Nomes de arquivo são gerados estritamente como `<execution_id>.<formato>` (nunca derivados de entrada do usuário ou título da página).
- Caminhos são resolvidos com `Path.resolve()` e validados para permanecer dentro de `EXPORT_DIR`.
- Apenas `json`, `csv` e `xlsx` são permitidos (`OutputFormat`).
- **Mitigação de Formula Injection em CSV / Excel (CWE-1236):** células textuais iniciadas por `=`, `+`, `-`, `@`, `\t` ou `\r` (inclusive após espaços iniciais) são neutralizadas com prefixo `'` e gravadas com tipo string explícito (`data_type = "s"`) no XLSX.

### 2.5 Autenticação (`app/api/dependencies.py`)

- Autenticação opcional por `X-API-Key` controlada por `API_KEY` no ambiente do servidor (**obrigatória** quando `APP_ENV=production`).
- Verificada em tempo constante com `hmac.compare_digest` para evitar *timing attacks*.
- Protege todos os endpoints `/api/v1/automations*` e `/api/v1/metrics`, retornando `401 UNAUTHORIZED` quando a chave falta ou é inválida.
- Endpoints públicos limitam-se a `GET /`, `GET /api/v1/health` e documentação OpenAPI.
- Cabeçalhos HTTP defensivos (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy` e `Cache-Control: no-store` em `/api/*`) aplicados nas respostas.
- No dashboard, a chave informada fica apenas em `sessionStorage`, exportações são baixadas via `fetch` autenticado + `Blob` (sem expor chave na URL) e links `source_url` só viram `<a>` quando usam `http://` ou `https://`.

### 2.6 Segredos, Logs e Respostas de Erro

- Segredos (`GEMINI_API_KEY`, `API_KEY`, `POSTGRES_PASSWORD`, `DATABASE_URL`, `REDIS_URL`) são lidos exclusivamente de variáveis de ambiente (`.env` está no `.gitignore`).
- `docker-compose.yml` exige `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` e `REDIS_PASSWORD` do `.env` (sem credenciais padrão fixas), habilita `--requirepass` no Redis e publica portas exclusivamente em `127.0.0.1`.
- Dependências travadas em `requirements.lock` e `frontend/package-lock.json`, com auditoria automatizada via `pip-audit` no GitHub Actions (`.github/workflows/ci.yml` com `permissions: contents: read`).
- Logs estruturados em JSON (`app/core/logging.py`) não registram chaves, tokens, headers ou HTML bruto.
- Respostas de erro da API retornam apenas `error_code` e uma `message` segura — nunca stack traces ou detalhes internos.

## 3. Uso Responsável e Limitações Conhecidas

- **Operação somente leitura:** não envia formulários, não publica conteúdo, não altera registros externos e não realiza transações.
- **Sem evasão:** não contorna CAPTCHAs, paywalls, autenticação ou mecanismos anti-bot.
- **Apenas alvos autorizados:** o usuário é responsável por respeitar termos de uso, limites de acesso e leis de privacidade aplicáveis.
- **Sem rate limiting / JWT multi-usuário ainda:** se expor a API publicamente, coloque-a atrás de um proxy reverso com TLS, rate limiting e controles de identidade mais robustos.
