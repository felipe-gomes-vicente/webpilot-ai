import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, api, getStoredApiKey, setStoredApiKey } from "./api";
import { ExecutionDrawer } from "./components/ExecutionDrawer";
import { ExecutionsTable } from "./components/ExecutionsTable";
import type { StatusFilter } from "./components/ExecutionsTable";
import { LogoIcon } from "./components/Icons";
import { NewAutomationForm } from "./components/NewAutomationForm";
import { StatCards } from "./components/StatCards";
import { isActive } from "./format";
import type { AutomationRequest, AutomationResponse, HealthResponse } from "./types";

interface Toast {
  id: number;
  tone: "success" | "error" | "info";
  title: string;
  message?: string;
}

const ACTIVE_POLL_MS = 2500;
const IDLE_POLL_MS = 15000;

export default function App() {
  const [executions, setExecutions] = useState<AutomationResponse[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filter, setFilter] = useState<StatusFilter>("all");
  const [search, setSearch] = useState("");
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [apiKeySet, setApiKeySet] = useState(() => Boolean(getStoredApiKey()));
  const toastId = useRef(0);

  const pushToast = useCallback((toast: Omit<Toast, "id">) => {
    const id = ++toastId.current;
    setToasts((current) => [...current, { ...toast, id }]);
    window.setTimeout(() => setToasts((current) => current.filter((t) => t.id !== id)), 5000);
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [list, healthResponse] = await Promise.all([api.listAutomations(100), api.health()]);
      setExecutions(list);
      setHealth(healthResponse);
      setApiOnline(true);
    } catch {
      setApiOnline(false);
    } finally {
      setLoading(false);
    }
  }, []);

  const hasActive = useMemo(() => executions.some((e) => isActive(e.status)), [executions]);

  // Adaptive polling: fast while runs are queued/running, slow otherwise.
  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    const handle = window.setInterval(() => void refresh(), hasActive ? ACTIVE_POLL_MS : IDLE_POLL_MS);
    return () => window.clearInterval(handle);
  }, [hasActive, refresh]);

  // Notify when a tracked execution transitions to a terminal state.
  const previousStatuses = useRef<Map<string, string>>(new Map());
  useEffect(() => {
    const previous = previousStatuses.current;
    for (const execution of executions) {
      const before = previous.get(execution.execution_id);
      if (before && isActive(before as AutomationResponse["status"]) && !isActive(execution.status)) {
        if (execution.status === "completed") {
          pushToast({
            tone: "success",
            title: "Automation completed",
            message: `${execution.item_count} items extracted.`,
          });
        } else {
          pushToast({
            tone: "error",
            title: "Automation failed",
            message: execution.errors[0]?.message ?? "See execution details.",
          });
        }
      }
      previous.set(execution.execution_id, execution.status);
    }
  }, [executions, pushToast]);

  const handleSubmit = async (payload: AutomationRequest) => {
    setSubmitting(true);
    try {
      const queued = await api.createAutomationAsync(payload);
      setExecutions((current) => [queued, ...current]);
      previousStatuses.current.set(queued.execution_id, queued.status);
      setSelectedId(queued.execution_id);
      pushToast({ tone: "info", title: "Automation queued", message: "Tracking progress live." });
    } catch (error) {
      const message = error instanceof ApiError ? error.message : "Could not reach the API.";
      const title = error instanceof ApiError ? error.code : "Network error";
      pushToast({ tone: "error", title, message });
    } finally {
      setSubmitting(false);
    }
  };

  const configureApiKey = () => {
    const current = getStoredApiKey();
    const entered = window.prompt(
      "Enter X-API-Key for this browser session (leave empty to clear):",
      current,
    );
    if (entered === null) return;
    setStoredApiKey(entered);
    setApiKeySet(Boolean(entered.trim()));
    pushToast({
      tone: "info",
      title: entered.trim() ? "API key updated" : "API key cleared",
      message: "Stored in sessionStorage only.",
    });
    void refresh();
  };

  const selected = executions.find((e) => e.execution_id === selectedId) ?? null;

  return (
    <div className="app">
      <div className="backdrop" aria-hidden="true" />

      <header className="topbar">
        <div className="brand">
          <LogoIcon />
          <div>
            <span className="brand__name">WebPilot AI</span>
            <span className="brand__tag">Structured web extraction</span>
          </div>
        </div>
        <div className="topbar__right">
          <span
            className={`health ${apiOnline === null ? "" : apiOnline ? "health--ok" : "health--down"}`}
            title={health ? `Environment: ${health.app_env}` : undefined}
          >
            <span className="health__dot" aria-hidden="true" />
            {apiOnline === null ? "Connecting…" : apiOnline ? `API online · v${health?.version ?? ""}` : "API offline"}
          </span>
          <button type="button" className="btn btn--ghost btn--sm" onClick={configureApiKey}>
            {apiKeySet ? "API key set" : "API key"}
          </button>
          <a className="btn btn--ghost btn--sm" href="/docs" target="_blank" rel="noopener noreferrer">
            API docs
          </a>
        </div>
      </header>

      <main className="main">
        <section className="hero">
          <h1>
            Turn any allowed page into <span className="gradient-text">validated data</span>
          </h1>
          <p>
            Playwright navigates, Gemini interprets, Pydantic validates. Every record keeps its source and evidence.
          </p>
        </section>

        <StatCards executions={executions} />

        <div className="layout">
          <NewAutomationForm submitting={submitting} onSubmit={handleSubmit} />
          <ExecutionsTable
            executions={executions}
            loading={loading}
            selectedId={selectedId}
            filter={filter}
            search={search}
            onFilterChange={setFilter}
            onSearchChange={setSearch}
            onSelect={setSelectedId}
            onRefresh={() => void refresh()}
          />
        </div>
      </main>

      <footer className="footer">
        Read-only automation · Domain allowlist &amp; SSRF protection enforced server-side
      </footer>

      <ExecutionDrawer execution={selected} onClose={() => setSelectedId(null)} />

      <div className="toasts" aria-live="polite">
        {toasts.map((toast) => (
          <div key={toast.id} className={`toast toast--${toast.tone}`}>
            <strong>{toast.title}</strong>
            {toast.message && <span>{toast.message}</span>}
          </div>
        ))}
      </div>
    </div>
  );
}
