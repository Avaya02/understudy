"use client";

import { costPerThousand, pct, type DemoReport, type ModelScore } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Skeleton } from "./ui";

const STUDENT = "student";
const BASE = "qwen-2b";
const BIG = "gemini";
const TEACHER = "qwen-9b";

function Stat({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="bg-surface px-5 py-5">
      <p className="text-xs font-medium text-muted">{label}</p>
      <p className="mt-2 font-mono text-3xl font-semibold tracking-tight text-ink tabular-nums">{value}</p>
      <p className="mt-1.5 text-xs leading-relaxed text-muted">{note}</p>
    </div>
  );
}

export function HeadlineStats() {
  const state = useApi<DemoReport>("/api/report/latest");

  if (state.status === "loading") {
    return <Skeleton className="h-[132px] w-full rounded-xl" />;
  }
  if (state.status !== "ready") {
    return (
      <p className="rounded-xl border border-line bg-surface px-5 py-4 text-sm text-muted">
        Headline numbers appear once the API is running and a report card exists.
      </p>
    );
  }

  const scores = new Map<string, ModelScore>(state.data.report.scores.map((score) => [score.model, score]));
  const student = scores.get(STUDENT);
  const base = scores.get(BASE);
  const big = scores.get(BIG);
  const teacher = scores.get(TEACHER);
  if (!student) return null;
  const reference = big ?? teacher;
  const verdict = state.data.report.go_live;

  return (
    <div>
      <div className="grid grid-cols-1 gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="Field accuracy, held-out layouts"
          value={pct(student.overall_accuracy)}
          note={base ? `Base model before training: ${pct(base.overall_accuracy)}` : "Fine-tuned student"}
        />
        <Stat
          label="Invoices with every field right"
          value={pct(student.fully_correct_rate)}
          note={reference ? `${state.data.labels[reference.model] ?? reference.model}: ${pct(reference.fully_correct_rate)}` : ""}
        />
        <Stat
          label="Checker precision"
          value={pct(student.checker_precision)}
          note="Of the answers the label-free checker passed, the share fully right"
        />
        <Stat
          label="Cost per 1,000 invoices"
          value={`$${costPerThousand(student).toFixed(2)}`}
          note={
            big
              ? `Gemini 3.1 Flash-Lite: $${costPerThousand(big).toFixed(2)}`
              : "Runs on a laptop CPU or GPU; no API bill"
          }
        />
      </div>
      {verdict && (
        <p className="mt-4 flex flex-wrap items-center gap-2 text-sm text-muted">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${
              verdict.passed ? "bg-good/15 text-good" : "bg-bad/10 text-bad"
            }`}
          >
            <span className="size-1.5 rounded-full bg-current" />
            {verdict.passed ? "Cleared the go-live bar" : "Not yet past the go-live bar"}
          </span>
          {verdict.passed
            ? "The router may send it all traffic."
            : "The router keeps it in shadow or canary mode, with the big model as fallback."}
        </p>
      )}
    </div>
  );
}
