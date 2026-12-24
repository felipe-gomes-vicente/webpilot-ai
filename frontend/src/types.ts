// Types mirroring the FastAPI contracts in app/schemas/automation.py and extraction.py.

export type AutomationStatus = "queued" | "running" | "completed" | "failed";
export type OutputFormat = "json" | "csv" | "xlsx";
export type ScalarValue = string | number | boolean | null;

export interface ErrorDetail {
  code: string;
  message: string;
}

export interface ExtractedItem {
  data: Record<string, ScalarValue>;
  evidence: Record<string, string>;
  source_url: string;
  source_title: string;
  extracted_at: string;
  validation_status: string;
}

export interface AutomationResponse {
  execution_id: string;
  status: AutomationStatus;
  source_url: string;
  final_url: string | null;
  instruction: string;
  items: ExtractedItem[];
  item_count: number;
  validation_status: string;
  model: string | null;
  warnings: string[];
  errors: ErrorDetail[];
  export_files: string[];
  started_at: string;
  finished_at: string | null;
}

export interface AutomationRequest {
  url: string;
  instruction: string;
  fields: string[];
  output_formats: OutputFormat[];
  max_pages: number;
  timeout_seconds: number;
}

export interface HealthResponse {
  status: string;
  app_env: string;
  version: string;
}
