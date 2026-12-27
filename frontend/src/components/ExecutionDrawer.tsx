import { useEffect, useMemo, useState } from "react";
import { ApiError, api } from "../api";
import type { AutomationResponse, OutputFormat, ScalarValue } from "../types";
import {
  exportFormatFromFile,
  formatDateTime,
  formatDuration,
  isActive,
  isSafeHttpUrl,
  shortId,
} from "../format";
import { AlertIcon, CloseIcon, DownloadIcon, ExternalIcon } from "./Icons";
import { StatusBadge } from "./StatusBadge";

interface Props {
  execution: AutomationResponse | null;
  onClose: () => void;
}

function renderValue(value: ScalarValue) {
  if (value === null) return <span className="null">null</span>;
  if (typeof value === "boolean") return value ? "true" : "false";
  return String(value);
}

export function ExecutionDrawer({ execution, onClose }: Props) {
  const [copied, setCopied] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const open = execution !== null;

  useEffect(() => {
    setDownloadError(null);
  }, [execution?.execution_id]);

  const handleDownload = async (format: OutputFormat, filename: string) => {
    if (!execution) return;
    setDownloadError(null);
    try {
      await api.downloadExport(execution.execution_id, format, filename);
    } catch (err) {
      setDownloadError(err instanceof ApiError ? err.message : "Failed to download export file.");
    }
  };

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const columns = useMemo(() => {
    if (!execution) return [];
    const keys: string[] = [];
    for (const item of execution.items) {
      for (const key of Object.keys(item.data)) if (!keys.includes(key)) keys.push(key);
    }
    return keys;
  }, [execution]);

  const copyId = async () => {
    if (!execution) return;
    try {
      await navigator.clipboard.writeText(execution.execution_id);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };

  return (
    <>
      <div className={`scrim ${open ? "is-open" : ""}`} onClick={onClose} aria-hidden="true" />
      <aside
        className={`drawer ${open ? "is-open" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label="Execution details"
        aria-hidden={!open}
      >
        {execution && (
          <>
            <header className="drawer__header">
              <div className="drawer__heading">
                <StatusBadge status={execution.status} />
                <button type="button" className="id-pill mono" onClick={copyId} title="Copy execution ID">
                  {copied ? "Copied!" : shortId(execution.execution_id)}
                </button>
              </div>
              <button type="button" className="btn btn--ghost btn--icon" onClick={onClose} aria-label="Close">
                <CloseIcon />
              </button>
            </header>

            <div className="drawer__body">
              {isActive(execution.status) && (
                <div className="progress" role="status">
                  <div className="progress__bar" />
                  <span>
                    {execution.status === "queued"
                      ? "Waiting in queue…"
                      : "Navigating, planning and extracting…"}
                  </span>
                </div>
              )}

              <p className="drawer__instruction">“{execution.instruction}”</p>

              <dl className="meta">
                <div>
                  <dt>Source</dt>
                  <dd>
                    {isSafeHttpUrl(execution.source_url) ? (
                      <a href={execution.source_url} target="_blank" rel="noopener noreferrer">
                        {execution.source_url} <ExternalIcon width={13} height={13} />
                      </a>
                    ) : (
                      <span className="mono">{execution.source_url}</span>
                    )}
                  </dd>
                </div>
                {execution.final_url && execution.final_url !== execution.source_url && (
                  <div>
                    <dt>Final URL</dt>
                    <dd className="mono">{execution.final_url}</dd>
                  </div>
                )}
                <div>
                  <dt>Model</dt>
                  <dd className="mono">{execution.model ?? "—"}</dd>
                </div>
                <div>
                  <dt>Validation</dt>
                  <dd>{execution.validation_status}</dd>
                </div>
                <div>
                  <dt>Started</dt>
                  <dd>{formatDateTime(execution.started_at)}</dd>
                </div>
                <div>
                  <dt>Duration</dt>
                  <dd className="mono">{formatDuration(execution.started_at, execution.finished_at)}</dd>
                </div>
              </dl>

              {execution.errors.length > 0 && (
                <div className="callout callout--error" role="alert">
                  <AlertIcon />
                  <div>
                    {execution.errors.map((error, index) => (
                      <p key={`${error.code}-${index}`}>
                        <strong className="mono">{error.code}</strong> — {error.message}
                      </p>
                    ))}
                  </div>
                </div>
              )}

              {execution.warnings.length > 0 && (
                <div className="callout callout--warning">
                  <AlertIcon />
                  <ul>
                    {execution.warnings.map((warning, index) => (
                      <li key={index}>{warning}</li>
                    ))}
                  </ul>
                </div>
              )}

              {execution.export_files.length > 0 && (
                <section className="section">
                  <h3 className="section__title">Exports</h3>
                  {downloadError && (
                    <p className="form__error" role="alert">
                      {downloadError}
                    </p>
                  )}
                  <div className="exports">
                    {execution.export_files.map((file) => {
                      const format = exportFormatFromFile(file);
                      if (!format) return null;
                      return (
                        <button
                          key={file}
                          type="button"
                          className={`export export--${format}`}
                          onClick={() => void handleDownload(format, file)}
                        >
                          <span className="export__ext">{format.toUpperCase()}</span>
                          <span className="export__name mono">{file}</span>
                          <DownloadIcon />
                        </button>
                      );
                    })}
                  </div>
                </section>
              )}

              <section className="section">
                <h3 className="section__title">
                  Extracted items <span className="count">{execution.item_count}</span>
                </h3>
                {execution.items.length === 0 ? (
                  <p className="muted small">
                    {isActive(execution.status) ? "Results will appear here when the run completes." : "No items were extracted."}
                  </p>
                ) : (
                  <div className="table-wrap table-wrap--inner">
                    <table className="table table--dense">
                      <thead>
                        <tr>
                          <th scope="col" className="num">
                            #
                          </th>
                          {columns.map((column) => (
                            <th key={column} scope="col">
                              {column}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {execution.items.map((item, index) => (
                          <tr key={index}>
                            <td className="num muted mono">{index + 1}</td>
                            {columns.map((column) => (
                              <td key={column} title={item.evidence[column] ? `Evidence: ${item.evidence[column]}` : undefined}>
                                {renderValue(item.data[column] ?? null)}
                                {item.evidence[column] && <span className="evidence-dot" aria-label="Has evidence" />}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </div>
          </>
        )}
      </aside>
    </>
  );
}
