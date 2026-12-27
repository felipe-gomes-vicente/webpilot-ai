> **Language:** **English** | [Português](security.pt-BR.md)

# WebPilot AI — Security & Responsible Use

This document summarizes the security controls and boundaries implemented in **WebPilot AI**.

## 1. Threat Model

Because WebPilot AI navigates to user-supplied URLs and feeds external web content to a language model, the primary risks are:

1. **Server-Side Request Forgery (SSRF) & DNS rebinding** targeting internal services, loopback, or cloud metadata endpoints.
2. **Prompt injection** embedded inside web page content or user instructions.
3. **Path traversal** when writing or downloading exported files.
4. **Secret leakage** in Git, logs, or API error responses.
5. **Unauthorized API access** when exposed beyond localhost.

## 2. Implemented Controls

### 2.1 URL Validation & SSRF Protection (`app/core/security.py`)

Before any navigation starts, and on **every** outbound request intercepted by Playwright (`page.route("**/*")`):

- **Allowed schemes only:** Only `http` and `https` network requests are permitted (`file:`, `ftp:`, `javascript:`, etc. are rejected with `INVALID_URL`; non-network `data:`/`blob:` sub-resources are allowed safely).
- **Sub-resource & iframe SSRF protection:** All sub-resources (`fetch`, `XHR`, `<img>`, `<script>`, stylesheets) and `<iframe>` navigations are checked against blocked hostnames, private/loopback/metadata IP ranges, and DNS resolution (preventing in-page SSRF against internal services such as Redis or PostgreSQL). All frame navigations must additionally match `ALLOWED_DOMAINS`.
- **No embedded credentials:** URLs containing `username` or `password` are rejected.
- **Blocked hostnames:** `localhost`, `metadata.google.internal`, and `metadata.goog` are unconditionally rejected (`UNSAFE_DESTINATION`).
- **Blocked IP ranges:** Loopback, private (RFC 1918 / RFC 4193), link-local, multicast, reserved, unspecified, IPv4-mapped IPv6 variants (e.g. `::ffff:127.0.0.1`), and cloud metadata IPs (`169.254.169.254`, `100.100.100.200`) are blocked.
- **Server-side domain allowlist:** Only exact domains or subdomains matching `ALLOWED_DOMAINS` (configured on the server, never accepted from the client request) are allowed (`DOMAIN_NOT_ALLOWED`).
- **DNS resolution check:** All resolved A/AAAA records must be public IPs.
- **Redirect & pagination revalidation:** Final URLs after navigation and every discovered `next` link during pagination are revalidated with `validate_url`. Blocked `next` links terminate pagination safely.

### 2.2 Browser Isolation (`app/browser/browser_manager.py`)

- Launches Chromium in headless mode inside isolated contexts (`new_context`).
- No persistent cookies, sessions, or local storage are retained across executions.
- `ignore_https_errors=False` (strict TLS verification).
- `accept_downloads=False`.
- Strict navigation timeouts (`BROWSER_TIMEOUT_MS`, bounded by `MAX_EXECUTION_SECONDS`).
- Process-wide concurrency limit (`MAX_CONCURRENT_BROWSERS`, enforced via `asyncio.Semaphore`) to prevent resource-exhaustion DoS.
- Guaranteed resource cleanup (`try`/`finally` and async context manager).
- In Docker (`Dockerfile` & `docker-compose.yml`), `api` and `worker` run as non-root `appuser` with `init: true`, `shm_size: "1gb"`, and `no-new-privileges:true`.

### 2.3 Prompt Injection & AI Boundaries (`app/agents/`)

- Both user instructions and captured page content are serialized as structured JSON payloads explicitly labeled as **untrusted data**.
- System instructions forbid overriding policies, disclosing secrets, or issuing commands.
- The LLM has **no direct access** to the shell, filesystem, database, or browser.
- `ExtractionPlan` uses `extra="forbid"` and clamps `max_pages` to server-side `MAX_PAGES_PER_EXECUTION`.
- `LLMExtractor` validates all outputs strictly against Pydantic schemas (`extra="forbid"`), fills missing fields with `null` instead of fabricating values, records textual `evidence`, and allows at most `LLM_MAX_CORRECTION_RETRIES` (default `1`) correction attempt.

### 2.4 Export Safety (`app/services/export_service.py`)

- Filenames are generated strictly as `<execution_id>.<format>` (never derived from user input or page titles).
- Paths are resolved with `Path.resolve()` and verified to remain inside `EXPORT_DIR`.
- Only `json`, `csv`, and `xlsx` are allowed (`OutputFormat` enum).
- **CSV / Excel formula injection mitigation (CWE-1236):** String cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` (including after leading spaces) are neutralized with a leading `'` and written with explicit string cell types (`data_type = "s"`) in XLSX.

### 2.5 Authentication (`app/api/dependencies.py`)

- Optional `X-API-Key` authentication controlled by `API_KEY` in the server environment (**mandatory** when `APP_ENV=production`).
- Verified in constant time using `hmac.compare_digest` to prevent timing attacks.
- Protects all `/api/v1/automations*` and `/api/v1/metrics` endpoints, returning `401 UNAUTHORIZED` on missing or invalid keys.
- Public endpoints are limited to `GET /`, `GET /api/v1/health`, and OpenAPI documentation.
- Defensive HTTP headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, and `Cache-Control: no-store` on `/api/*`) are applied to responses.
- In the dashboard, any entered API key is stored only in `sessionStorage`, exports are downloaded via authenticated `fetch` + `Blob` (never exposing keys in URLs), and `source_url` links are rendered only for `http://` or `https://` schemes.

### 2.6 Secrets, Logging & Error Responses

- Secrets (`GEMINI_API_KEY`, `API_KEY`, `POSTGRES_PASSWORD`, `DATABASE_URL`, `REDIS_URL`) are loaded exclusively from environment variables (`.env` is gitignored).
- `docker-compose.yml` requires `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `REDIS_PASSWORD` from `.env` (no hardcoded default credentials), enables Redis `--requirepass`, and binds published ports exclusively to `127.0.0.1`.
- Dependencies are pinned in `requirements.lock` and `frontend/package-lock.json`, and audited automatically with `pip-audit` in GitHub Actions (`.github/workflows/ci.yml` with `permissions: contents: read`).
- Structured JSON logs (`app/core/logging.py`) exclude keys, tokens, headers, and raw page payloads.
- API error responses return only `error_code` and a safe `message` — never stack traces or internal details.

## 3. Responsible Use & Known Limitations

- **Read-only MVP:** Does not submit forms, publish content, modify external records, or perform transactions.
- **No evasion:** Does not bypass CAPTCHAs, paywalls, authentication walls, or anti-bot mechanisms.
- **Authorized targets only:** Users are responsible for complying with site terms of service, access limits, and applicable privacy laws.
- **No rate limiting / JWT multi-tenancy yet:** If exposing the API to the public internet, place it behind a reverse proxy with TLS, rate limiting, and stronger identity controls.
