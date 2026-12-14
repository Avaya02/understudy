"use client";

import { FIELD_NAMES, costPerThousand, pct, type DemoReport, type Extraction, type GoLiveVerdict, type ModelScore } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Card, Code, EmptyState, ErrorState, Skeleton } from "./ui";

const STUDENT = "student";
const SHORT_NAMES: Record<string, string> = {
  regex: "Regex rules",
  "qwen-2b": "Base 2B",
  student: "Student 2B",
  "qwen-9b": "Teacher 9B",
  gemini: "Gemini",
};
const DISPLAY_ORDER = ["regex", "qwen-2b", "student", "qwen-9b", "gemini"];

function ordered(scores: ModelScore[]): ModelScore[] {
  const rank = (model: string) => {
    const index = DISPLAY_ORDER.indexOf(model);
    return index === -1 ? DISPLAY_ORDER.length : index;
  };
  return [...scores].sort((first, second) => rank(first.model) - rank(second.model));
}

export function ReportCard() {
  const state = useApi<DemoReport>("/api/report/latest");

  if (state.status === "loading") {
    return (
      <div className="space-y-4">
        <Skeleton className="h-64 w-full rounded-xl" />
        <Skeleton className="h-96 w-full rounded-xl" />
      </div>
    );
  }
  if (state.status === "error") return <ErrorState message={state.message} />;
  if (state.status === "empty") {
    return <EmptyState title="No report card yet" hint={<>Run <Code>uv run understudy report</Code> after an eval.</>} />;
  }

  const { report, labels } = state.data;
  const scores = ordered(report.scores);
  const invoices = Math.max(...scores.map((score) => score.invoices_scored));

  return (
    <div className="space-y-10">
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-muted">
                <th className="px-4 py-3 font-medium">Model</th>
                <th className="px-4 py-3 text-right font-medium">Field accuracy</th>
                <th className="px-4 py-3 text-right font-medium">Fully right</th>
                <th className="px-4 py-3 text-right font-medium">Checker pass</th>
                <th className="px-4 py-3 text-right font-medium">Checker precision</th>
                <th className="px-4 py-3 text-right font-medium">Mean latency</th>
                <th className="px-4 py-3 text-right font-medium">Cost / 1k</th>
              </tr>
            </thead>
            <tbody className="font-mono text-[13px] tabular-nums">
              {scores.map((score) => {
                const isStudent = score.model === STUDENT;
                return (
                  <tr
                    key={score.model}
                    className={`border-b border-line/60 last:border-0 ${isStudent ? "bg-accent-soft/60" : ""}`}
                  >
                    <td className="px-4 py-3 font-sans">
                      <span className={isStudent ? "font-medium text-accent" : "text-ink"}>
                        {labels[score.model] || score.model}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right text-ink">{pct(score.overall_accuracy)}</td>
                    <td className="px-4 py-3 text-right text-ink">{pct(score.fully_correct_rate)}</td>
                    <td className="px-4 py-3 text-right text-ink">{pct(score.checker_pass_rate)}</td>
                    <td className="px-4 py-3 text-right text-ink">
                      {score.checker_pass_rate > 0 ? pct(score.checker_precision) : "n/a"}
                    </td>
                    <td className="px-4 py-3 text-right text-muted">{Math.round(score.mean_latency_ms).toLocaleString()} ms</td>
                    <td className="px-4 py-3 text-right text-muted">${costPerThousand(score).toFixed(2)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="border-t border-line px-4 py-3 text-xs text-muted">
          {invoices} held-out invoices in layouts no model trained on · run {report.run_id} · total eval cost $
          {report.total_cost_usd.toFixed(4)}. Latency for local models was measured on the GPU used for the run.
        </p>
      </Card>

      <div>
        <h3 className="text-base font-semibold text-ink">Accuracy by field</h3>
        <p className="mt-1 text-sm text-muted">Share of held-out invoices where each model got the field exactly right.</p>
        <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {(Object.keys(FIELD_NAMES) as (keyof Extraction)[]).map((field) => (
            <FieldChart key={field} field={field} scores={scores} />
          ))}
        </div>
      </div>

      {report.go_live && <GoLive verdict={report.go_live} />}
    </div>
  );
}

function FieldChart({ field, scores }: { field: keyof Extraction; scores: ModelScore[] }) {
  return (
    <Card className="p-4">
      <p className="text-sm font-medium text-ink">{FIELD_NAMES[field]}</p>
      <div className="mt-3 space-y-2">
        {scores.map((score) => {
          const value = score.field_accuracy[field] ?? 0;
          const isStudent = score.model === STUDENT;
          return (
            <div key={score.model} className="grid grid-cols-[5.5rem_1fr_3rem] items-center gap-2 text-xs">
              <span className={isStudent ? "font-medium text-accent" : "text-muted"}>
                {SHORT_NAMES[score.model] ?? score.model}
              </span>
              <div className="h-2 overflow-hidden rounded-full bg-surface-2">
                <div
                  className={`h-full rounded-full ${isStudent ? "bg-accent" : "bg-bar-muted"}`}
                  style={{ width: `${value * 100}%` }}
                />
              </div>
              <span className={`text-right font-mono tabular-nums ${isStudent ? "text-ink" : "text-muted"}`}>
                {(value * 100).toFixed(0)}%
              </span>
            </div>
          );
        })}
      </div>
    </Card>
  );
}

function GoLive({ verdict }: { verdict: GoLiveVerdict }) {
  return (
    <Card className="p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-base font-semibold text-ink">Go-live bar</h3>
        <span className={`text-sm font-medium ${verdict.passed ? "text-good" : "text-bad"}`}>
          {verdict.passed ? "Ready for all traffic" : "Not ready: shadow or canary only"}
        </span>
      </div>
      <p className="mt-1 text-sm text-muted">
        Set in <Code>understudy.toml</Code>. The router refuses full mode until the student clears every line.
      </p>
      <div className="mt-6 space-y-6">
        {verdict.checks.map((check) => (
          <div key={check.name}>
            <div className="flex items-baseline justify-between text-sm">
              <span className="text-ink">{check.name}</span>
              <span className="font-mono tabular-nums">
                <span className={check.passed ? "text-good" : "text-bad"}>{pct(check.value)}</span>
                <span className="text-muted"> / needs {pct(check.minimum, 0)}</span>
              </span>
            </div>
            <div className="relative mt-2 h-2.5 rounded-full bg-surface-2">
              <div
                className={`h-full rounded-full ${check.passed ? "bg-good" : "bg-bad"}`}
                style={{ width: `${check.value * 100}%` }}
              />
              <div
                className="absolute -top-1 h-[18px] w-0.5 rounded bg-ink"
                style={{ left: `${check.minimum * 100}%` }}
                aria-hidden
              />
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}
