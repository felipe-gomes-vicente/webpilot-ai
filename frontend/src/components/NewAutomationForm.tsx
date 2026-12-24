import { useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import type { AutomationRequest, OutputFormat } from "../types";
import { CloseIcon, GlobeIcon, SparkIcon } from "./Icons";

const ALL_FORMATS: OutputFormat[] = ["json", "csv", "xlsx"];

const PRESETS: { label: string; request: Partial<AutomationRequest> }[] = [
  {
    label: "Book catalog",
    request: {
      url: "https://books.toscrape.com/",
      instruction: "Extract the books listed on this page.",
      fields: ["title", "price", "availability", "rating"],
    },
  },
  {
    label: "Catalog · 3 pages",
    request: {
      url: "https://books.toscrape.com/",
      instruction: "Extract every book with its title and price.",
      fields: ["title", "price"],
      max_pages: 3,
    },
  },
];

interface Props {
  submitting: boolean;
  onSubmit: (payload: AutomationRequest) => Promise<void>;
}

export function NewAutomationForm({ submitting, onSubmit }: Props) {
  const [url, setUrl] = useState("https://books.toscrape.com/");
  const [instruction, setInstruction] = useState("");
  const [fields, setFields] = useState<string[]>(["title", "price"]);
  const [fieldDraft, setFieldDraft] = useState("");
  const [formats, setFormats] = useState<OutputFormat[]>(["json", "xlsx"]);
  const [maxPages, setMaxPages] = useState(1);
  const [timeoutSeconds, setTimeoutSeconds] = useState(60);
  const [localError, setLocalError] = useState<string | null>(null);

  const addField = (raw: string) => {
    const parts = raw
      .split(",")
      .map((p) => p.trim())
      .filter(Boolean);
    if (parts.length === 0) return;
    setFields((current) => {
      const next = [...current];
      for (const part of parts) if (!next.includes(part) && next.length < 30) next.push(part);
      return next;
    });
    setFieldDraft("");
  };

  const onFieldKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter" || event.key === ",") {
      event.preventDefault();
      addField(fieldDraft);
    } else if (event.key === "Backspace" && fieldDraft === "" && fields.length > 0) {
      setFields((current) => current.slice(0, -1));
    }
  };

  const toggleFormat = (format: OutputFormat) => {
    setFormats((current) =>
      current.includes(format) ? current.filter((f) => f !== format) : [...current, format],
    );
  };

  const applyPreset = (preset: Partial<AutomationRequest>) => {
    if (preset.url) setUrl(preset.url);
    if (preset.instruction) setInstruction(preset.instruction);
    if (preset.fields) setFields(preset.fields);
    setMaxPages(preset.max_pages ?? 1);
    setLocalError(null);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setLocalError(null);

    const trimmedUrl = url.trim();
    if (!/^https?:\/\//i.test(trimmedUrl)) {
      setLocalError("URL must start with http:// or https://");
      return;
    }
    if (!instruction.trim()) {
      setLocalError("Describe what should be extracted.");
      return;
    }
    if (formats.length === 0) {
      setLocalError("Select at least one output format.");
      return;
    }

    const pendingFields = fieldDraft.trim() ? [...fields, fieldDraft.trim()] : fields;
    await onSubmit({
      url: trimmedUrl,
      instruction: instruction.trim(),
      fields: Array.from(new Set(pendingFields)),
      output_formats: formats,
      max_pages: maxPages,
      timeout_seconds: timeoutSeconds,
    });
    setFieldDraft("");
  };

  return (
    <form className="card form" onSubmit={handleSubmit} noValidate>
      <header className="card__header">
        <div>
          <h2 className="card__title">New automation</h2>
          <p className="card__subtitle">Describe the data you need — WebPilot plans, navigates and validates.</p>
        </div>
      </header>

      <div className="presets" role="group" aria-label="Quick presets">
        {PRESETS.map((preset) => (
          <button
            key={preset.label}
            type="button"
            className="chip chip--ghost"
            onClick={() => applyPreset(preset.request)}
          >
            {preset.label}
          </button>
        ))}
      </div>

      <label className="field">
        <span className="field__label">Target URL</span>
        <div className="input-icon">
          <GlobeIcon />
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://books.toscrape.com/"
            required
            maxLength={2048}
            autoComplete="off"
          />
        </div>
        <span className="field__hint">Only domains in the server allowlist can be visited.</span>
      </label>

      <label className="field">
        <span className="field__label">Instruction</span>
        <textarea
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          placeholder="e.g. Extract the books with title, price and availability."
          rows={3}
          maxLength={2000}
          required
        />
        <span className="field__hint field__hint--right">{instruction.length}/2000</span>
      </label>

      <div className="field">
        <span className="field__label" id="fields-label">
          Fields
        </span>
        <div className="tags" aria-labelledby="fields-label">
          {fields.map((field) => (
            <span key={field} className="tag">
              {field}
              <button
                type="button"
                aria-label={`Remove field ${field}`}
                onClick={() => setFields((current) => current.filter((f) => f !== field))}
              >
                <CloseIcon width={12} height={12} />
              </button>
            </span>
          ))}
          <input
            value={fieldDraft}
            onChange={(e) => setFieldDraft(e.target.value)}
            onKeyDown={onFieldKeyDown}
            onBlur={() => addField(fieldDraft)}
            placeholder={fields.length === 0 ? "title, price…" : "Add field"}
            aria-label="Add field"
          />
        </div>
        <span className="field__hint">Press Enter or comma to add. Missing values are returned as null.</span>
      </div>

      <div className="field-row">
        <div className="field">
          <span className="field__label">Output formats</span>
          <div className="segmented" role="group" aria-label="Output formats">
            {ALL_FORMATS.map((format) => (
              <button
                key={format}
                type="button"
                className={formats.includes(format) ? "is-active" : ""}
                aria-pressed={formats.includes(format)}
                onClick={() => toggleFormat(format)}
              >
                {format.toUpperCase()}
              </button>
            ))}
          </div>
        </div>

        <label className="field field--compact">
          <span className="field__label">Max pages</span>
          <input
            type="number"
            min={1}
            max={50}
            value={maxPages}
            onChange={(e) => setMaxPages(Math.max(1, Math.min(50, Number(e.target.value) || 1)))}
          />
        </label>

        <label className="field field--compact">
          <span className="field__label">Timeout (s)</span>
          <input
            type="number"
            min={5}
            max={120}
            value={timeoutSeconds}
            onChange={(e) =>
              setTimeoutSeconds(Math.max(5, Math.min(120, Number(e.target.value) || 30)))
            }
          />
        </label>
      </div>

      {localError && (
        <p className="form__error" role="alert">
          {localError}
        </p>
      )}

      <button type="submit" className="btn btn--primary btn--block" disabled={submitting}>
        {submitting ? <span className="spinner" aria-hidden="true" /> : <SparkIcon />}
        {submitting ? "Queuing…" : "Run automation"}
      </button>
    </form>
  );
}
