"use client";

import { pct, type RouterStats } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Card, Code, EmptyState, ErrorState, Skeleton } from "./ui";

const MODES = [
  { name: "off", text: "Every request goes to the big model. The student is not called." },
  { name: "shadow", text: "The big model answers; the student runs beside it and its agreement is logged." },
  { name: "canary", text: "A fixed share of requests try the student first. Checker fails fall back." },
  { name: "full", text: "Every request tries the student first. Only allowed past the go-live bar." },
];

export function RouterPanel() {
  const state = useApi<RouterStats>("/api/router/stats");

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <Card className="min-w-0 p-5 lg:col-span-5">
        <p className="text-sm font-medium text-ink">Four modes</p>
        <ol className="mt-4 space-y-3">
          {MODES.map((mode) => {
            const active = state.status === "ready" && state.data.mode === mode.name;
            return (
              <li key={mode.name} className="flex gap-3 text-sm">
                <span
                  className={`mt-0.5 h-fit rounded px-1.5 py-0.5 font-mono text-[11px] ${
                    active ? "bg-accent text-white" : "bg-surface-2 text-muted"
                  }`}
                >
                  {mode.name}
                </span>
                <span className="text-muted">{mode.text}</span>
              </li>
            );
          })}
        </ol>
        <p className="mt-5 text-xs leading-relaxed text-muted">
          The router speaks the OpenAI chat API, so an agent switches by changing its base URL. A student answer the
          checker rejects is never served: the big model answers instead.
        </p>
      </Card>

      <div className="min-w-0 lg:col-span-7">
        {state.status === "loading" && <Skeleton className="h-full min-h-64 w-full rounded-xl" />}
        {state.status === "error" && <ErrorState message={state.message} />}
        {state.status === "empty" && (
          <EmptyState
            title="No replay yet"
            hint={
              <>
                Start the router with <Code>understudy serve --mode shadow</Code>, then run{" "}
                <Code>understudy replay --requests 1000</Code>.
              </>
            }
          />
        )}
        {state.status === "ready" && <ReplayStats stats={state.data} />}
      </div>
    </div>
  );
}

function ReplayStats({ stats }: { stats: RouterStats }) {
  const shadow = stats.mode === "shadow";
  const tiles = [
    {
      label: shadow ? "Agreed with the big model on every field" : "Served by the student",
      value: shadow ? pct(stats.agreement_rate) : pct(stats.student_served_rate),
    },
    {
      label: shadow ? "Field-level agreement" : "Fell back to the big model",
      value: shadow ? pct(stats.field_agreement) : pct(stats.fallback_rate),
    },
    {
      label: shadow ? "Student answers the checker would reject" : "Served answers fully right",
      value: shadow ? pct(stats.fallback_rate) : pct(stats.served_correct_rate),
    },
    { label: "Mean latency per request", value: `${(stats.mean_latency_ms / 1000).toFixed(1)} s` },
  ];

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-line px-5 py-3">
        <p className="text-sm font-medium text-ink">Last replay, {stats.mode} mode</p>
        <p className="font-mono text-[11px] text-muted">
          {stats.requests.toLocaleString()} requests · {stats.errors} errors · ${stats.total_cost_usd.toFixed(4)}
        </p>
      </div>
      <div className="grid grid-cols-2 gap-px bg-line">
        {tiles.map((tile) => (
          <div key={tile.label} className="bg-surface px-5 py-5">
            <p className="font-mono text-2xl font-semibold tabular-nums text-ink sm:text-3xl">{tile.value}</p>
            <p className="mt-1.5 text-xs text-muted">{tile.label}</p>
          </div>
        ))}
      </div>
      <p className="border-t border-line px-5 py-3 text-xs text-muted">
        Fresh synthetic invoices across all 12 layouts, sent through the router as OpenAI chat requests. Served
        answers fully right: {pct(stats.served_correct_rate)}.
      </p>
    </Card>
  );
}
