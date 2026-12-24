import type { ReactNode } from "react";
import type { AutomationResponse } from "../types";
import { CheckIcon, ClockIcon, LayersIcon, SparkIcon } from "./Icons";

interface StatCardProps {
  label: string;
  value: string;
  hint: string;
  icon: ReactNode;
  tone: "indigo" | "emerald" | "cyan" | "amber";
}

function StatCard({ label, value, hint, icon, tone }: StatCardProps) {
  return (
    <div className={`stat stat--${tone}`}>
      <div className="stat__icon">{icon}</div>
      <div className="stat__body">
        <span className="stat__label">{label}</span>
        <span className="stat__value">{value}</span>
        <span className="stat__hint">{hint}</span>
      </div>
    </div>
  );
}

export function StatCards({ executions }: { executions: AutomationResponse[] }) {
  const total = executions.length;
  const completed = executions.filter((e) => e.status === "completed").length;
  const failed = executions.filter((e) => e.status === "failed").length;
  const active = executions.filter((e) => e.status === "queued" || e.status === "running").length;
  const items = executions.reduce((sum, e) => sum + e.item_count, 0);
  const finished = completed + failed;
  const successRate = finished > 0 ? Math.round((completed / finished) * 100) : 0;

  const durations = executions
    .filter((e) => e.status === "completed" && e.finished_at)
    .map((e) => new Date(e.finished_at as string).getTime() - new Date(e.started_at).getTime());
  const avgSeconds =
    durations.length > 0 ? durations.reduce((a, b) => a + b, 0) / durations.length / 1000 : 0;

  return (
    <section className="stats" aria-label="Execution metrics">
      <StatCard
        tone="indigo"
        label="Executions"
        value={String(total)}
        hint={active > 0 ? `${active} in progress` : "No active runs"}
        icon={<SparkIcon />}
      />
      <StatCard
        tone="emerald"
        label="Success rate"
        value={finished > 0 ? `${successRate}%` : "—"}
        hint={`${completed} completed · ${failed} failed`}
        icon={<CheckIcon />}
      />
      <StatCard
        tone="cyan"
        label="Items extracted"
        value={items.toLocaleString()}
        hint="Validated records"
        icon={<LayersIcon />}
      />
      <StatCard
        tone="amber"
        label="Avg. duration"
        value={durations.length > 0 ? `${avgSeconds.toFixed(1)}s` : "—"}
        hint="Completed executions"
        icon={<ClockIcon />}
      />
    </section>
  );
}
