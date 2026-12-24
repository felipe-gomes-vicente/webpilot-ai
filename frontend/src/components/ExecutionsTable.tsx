import type { AutomationResponse, AutomationStatus } from "../types";
import { formatDuration, formatRelative, hostnameOf, shortId } from "../format";
import { InboxIcon, RefreshIcon, SearchIcon } from "./Icons";
import { StatusBadge } from "./StatusBadge";

export type StatusFilter = "all" | AutomationStatus;

const FILTERS: { value: StatusFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "running", label: "Active" },
  { value: "completed", label: "Completed" },
  { value: "failed", label: "Failed" },
];

interface Props {
  executions: AutomationResponse[];
  loading: boolean;
  selectedId: string | null;
  filter: StatusFilter;
  search: string;
  onFilterChange: (filter: StatusFilter) => void;
  onSearchChange: (value: string) => void;
  onSelect: (executionId: string) => void;
  onRefresh: () => void;
}

export function ExecutionsTable({
  executions,
  loading,
  selectedId,
  filter,
  search,
  onFilterChange,
  onSearchChange,
  onSelect,
  onRefresh,
}: Props) {
  const query = search.trim().toLowerCase();
  const visible = executions.filter((execution) => {
    const matchesFilter =
      filter === "all" ||
      (filter === "running"
        ? execution.status === "running" || execution.status === "queued"
        : execution.status === filter);
    const matchesSearch =
      !query ||
      execution.source_url.toLowerCase().includes(query) ||
      execution.instruction.toLowerCase().includes(query) ||
      execution.execution_id.toLowerCase().includes(query);
    return matchesFilter && matchesSearch;
  });

  return (
    <section className="card table-card">
      <header className="card__header card__header--split">
        <div>
          <h2 className="card__title">Executions</h2>
          <p className="card__subtitle">Live history — active runs refresh automatically.</p>
        </div>
        <button
          type="button"
          className="btn btn--ghost btn--icon"
          onClick={onRefresh}
          aria-label="Refresh executions"
          title="Refresh"
        >
          <RefreshIcon className={loading ? "spin" : undefined} />
        </button>
      </header>

      <div className="toolbar">
        <div className="segmented segmented--sm" role="tablist" aria-label="Filter by status">
          {FILTERS.map((option) => (
            <button
              key={option.value}
              type="button"
              role="tab"
              aria-selected={filter === option.value}
              className={filter === option.value ? "is-active" : ""}
              onClick={() => onFilterChange(option.value)}
            >
              {option.label}
            </button>
          ))}
        </div>
        <div className="input-icon input-icon--sm search">
          <SearchIcon />
          <input
            type="search"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search URL, instruction or ID"
            aria-label="Search executions"
          />
        </div>
      </div>

      {visible.length === 0 ? (
        <div className="empty">
          <InboxIcon width={32} height={32} />
          <p className="empty__title">{executions.length === 0 ? "No executions yet" : "No matches"}</p>
          <p className="empty__text">
            {executions.length === 0
              ? "Run your first automation using the form."
              : "Try a different filter or search term."}
          </p>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Status</th>
                <th scope="col">Source</th>
                <th scope="col" className="num">
                  Items
                </th>
                <th scope="col">Duration</th>
                <th scope="col">Started</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((execution) => (
                <tr
                  key={execution.execution_id}
                  className={selectedId === execution.execution_id ? "is-selected" : ""}
                  onClick={() => onSelect(execution.execution_id)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelect(execution.execution_id);
                    }
                  }}
                  tabIndex={0}
                  aria-label={`Open execution ${shortId(execution.execution_id)}`}
                >
                  <td>
                    <StatusBadge status={execution.status} />
                  </td>
                  <td className="cell-source">
                    <span className="cell-source__host">{hostnameOf(execution.source_url)}</span>
                    <span className="cell-source__instr" title={execution.instruction}>
                      {execution.instruction}
                    </span>
                  </td>
                  <td className="num mono">{execution.item_count}</td>
                  <td className="mono muted">
                    {formatDuration(execution.started_at, execution.finished_at)}
                  </td>
                  <td className="muted" title={execution.started_at}>
                    {formatRelative(execution.started_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
