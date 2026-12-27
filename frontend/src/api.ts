import type {
  AutomationRequest,
  AutomationResponse,
  HealthResponse,
  OutputFormat,
} from "./types";

const API_BASE = "/api/v1";
const API_KEY_STORAGE = "webpilot_api_key";

export function getStoredApiKey(): string {
  try {
    return window.sessionStorage.getItem(API_KEY_STORAGE) ?? "";
  } catch {
    return "";
  }
}

export function setStoredApiKey(key: string): void {
  try {
    const trimmed = key.trim();
    if (trimmed) {
      window.sessionStorage.setItem(API_KEY_STORAGE, trimmed);
    } else {
      window.sessionStorage.removeItem(API_KEY_STORAGE);
    }
  } catch {
    // Ignore storage errors in restricted browsing contexts.
  }
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function parseError(response: Response): Promise<ApiError> {
  let code = "HTTP_ERROR";
  let message = `Request failed with status ${response.status}.`;
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object") {
      const record = body as Record<string, unknown>;
      if (typeof record.error_code === "string") code = record.error_code;
      if (typeof record.message === "string") message = record.message;
      const detail = record.detail;
      if (Array.isArray(detail) && detail.length > 0) {
        // FastAPI request validation error (422)
        code = "VALIDATION_ERROR";
        message = detail
          .map((entry) => {
            const item = entry as { loc?: unknown[]; msg?: string };
            const field = Array.isArray(item.loc) ? item.loc.slice(1).join(".") : "";
            return field ? `${field}: ${item.msg ?? "invalid"}` : (item.msg ?? "invalid");
          })
          .join(" · ");
      } else if (detail && typeof detail === "object") {
        const inner = detail as Record<string, unknown>;
        if (typeof inner.error_code === "string") code = inner.error_code;
        if (typeof inner.message === "string") message = inner.message;
      }
    }
  } catch {
    // Non-JSON error body: keep the generic message.
  }
  return new ApiError(response.status, code, message);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const apiKey = getStoredApiKey();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(apiKey ? { "X-API-Key": apiKey } : {}),
  };
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { ...headers, ...(init?.headers ?? {}) },
  });
  if (!response.ok) throw await parseError(response);
  return (await response.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>("/health"),
  listAutomations: (limit = 50) =>
    request<AutomationResponse[]>(`/automations?limit=${limit}`),
  getAutomation: (executionId: string) =>
    request<AutomationResponse>(`/automations/${encodeURIComponent(executionId)}`),
  createAutomationAsync: (payload: AutomationRequest) =>
    request<AutomationResponse>("/automations/async", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  exportUrl: (executionId: string, format: OutputFormat) =>
    `${API_BASE}/automations/${encodeURIComponent(executionId)}/export?format=${format}`,
  downloadExport: async (executionId: string, format: OutputFormat, filename: string) => {
    const apiKey = getStoredApiKey();
    const response = await fetch(
      `${API_BASE}/automations/${encodeURIComponent(executionId)}/export?format=${format}`,
      {
        headers: apiKey ? { "X-API-Key": apiKey } : {},
      },
    );
    if (!response.ok) throw await parseError(response);
    const blob = await response.blob();
    const objectUrl = URL.createObjectURL(blob);
    try {
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
    } finally {
      URL.revokeObjectURL(objectUrl);
    }
  },
};
