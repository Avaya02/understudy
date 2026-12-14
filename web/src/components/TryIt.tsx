"use client";

import { useState } from "react";
import {
  FIELD_NAMES,
  fetchJson,
  formatValue,
  type ModelAnswer,
  type SampleSummary,
  type TryResult,
} from "@/lib/api";
import { apiErrorMessage, useApi } from "@/lib/useApi";
import { Card, ErrorState, Mark, Skeleton } from "./ui";

type Source = "sample" | "paste";

export function TryIt() {
  const samples = useApi<SampleSummary[]>("/api/samples");
  const [source, setSource] = useState<Source>("sample");
  const [pickedId, setPickedId] = useState<string | null>(null);
  const [pasted, setPasted] = useState("");
  const [result, setResult] = useState<TryResult | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const sampleList = samples.status === "ready" ? samples.data : [];
  const picked = sampleList.find((sample) => sample.id === pickedId) ?? sampleList[0] ?? null;
  const canRun = !running && (source === "sample" ? picked !== null : pasted.trim().length > 0);

  async function run() {
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const body = source === "sample" ? { sample_id: picked?.id } : { text: pasted };
      setResult(await fetchJson<TryResult>("/api/try", body));
    } catch (caught) {
      setError(apiErrorMessage(caught as Error));
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <Card className="flex min-w-0 flex-col overflow-hidden lg:col-span-5">
        <div className="flex border-b border-line text-sm" role="tablist">
          {(["sample", "paste"] as const).map((option) => (
            <button
              key={option}
              role="tab"
              aria-selected={source === option}
              onClick={() => setSource(option)}
              className={`flex-1 px-4 py-3 font-medium transition-colors ${
                source === option ? "bg-surface text-ink shadow-[inset_0_-2px_0_var(--accent)]" : "bg-surface-2/60 text-muted hover:text-ink"
              }`}
            >
              {option === "sample" ? "Held-out samples" : "Paste your own"}
            </button>
          ))}
        </div>

        {source === "sample" ? (
          <div className="flex flex-1 flex-col p-4">
            {samples.status === "loading" && <Skeleton className="h-9 w-full" />}
            {samples.status === "error" && <p className="text-sm text-bad">{samples.message}</p>}
            {(samples.status === "empty" || (samples.status === "ready" && sampleList.length === 0)) && (
              <p className="text-sm text-muted">No samples exported yet. Run: uv run understudy demo-export</p>
            )}
            {sampleList.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {sampleList.map((sample) => (
                  <button
                    key={sample.id}
                    onClick={() => setPickedId(sample.id)}
                    className={`rounded-md border px-2.5 py-1 font-mono text-xs transition-colors ${
                      picked?.id === sample.id
                        ? "border-accent bg-accent-soft text-accent"
                        : "border-line text-muted hover:border-faint hover:text-ink"
                    }`}
                  >
                    {sample.id.replace("inv-", "#")} · {sample.layout_id}
                  </button>
                ))}
              </div>
            )}
            {picked && (
              <pre className="mt-4 max-h-[22rem] flex-1 overflow-auto rounded-lg bg-surface-2 p-3 font-mono text-[11.5px] leading-relaxed text-ink">
                {picked.text}
              </pre>
            )}
          </div>
        ) : (
          <div className="flex flex-1 flex-col p-4">
            <label htmlFor="pasted" className="text-xs text-muted">
              Plain text of an Indian GST invoice. Only the student and the checker run on it, never the big model.
            </label>
            <textarea
              id="pasted"
              value={pasted}
              onChange={(event) => setPasted(event.target.value)}
              maxLength={10000}
              placeholder={"TAX INVOICE\nInvoice No: INV/2026-27/0042\nDate: 15/06/2026\nSeller GSTIN: ..."}
              className="mt-2 min-h-[22rem] flex-1 resize-y rounded-lg border border-line bg-surface-2 p-3 font-mono text-[12px] leading-relaxed text-ink outline-none placeholder:text-faint focus:border-accent"
            />
          </div>
        )}

        <div className="border-t border-line p-4">
          <button
            onClick={run}
            disabled={!canRun}
            className="w-full rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {running ? "Running the student…" : "Run the student"}
          </button>
        </div>
      </Card>

      <div className="min-w-0 lg:col-span-7">
        {error && <ErrorState message={error} />}
        {running && <RunningState />}
        {!running && !error && !result && (
          <Card className="grid h-full min-h-64 place-items-center px-6 py-12 text-center">
            <div>
              <p className="font-medium text-ink">Pick an invoice and run the student</p>
              <p className="mt-2 text-sm text-muted">
                You will see its JSON, the checker&apos;s verdict on each field and, for samples, whether each field
                matches the answer key.
              </p>
            </div>
          </Card>
        )}
        {result && !running && <TryResultView result={result} />}
      </div>
    </div>
  );
}

function RunningState() {
  return (
    <Card className="p-5">
      <p className="text-sm text-muted">The 2B student is reading the invoice. On a CPU this takes 5 to 30 seconds.</p>
      <div className="mt-5 space-y-2.5">
        {Array.from({ length: 8 }, (_, index) => (
          <Skeleton key={index} className="h-7 w-full" />
        ))}
      </div>
    </Card>
  );
}

function TryResultView({ result }: { result: TryResult }) {
  const student = result.student;
  const hasKey = result.answer !== null;
  return (
    <div className="space-y-4">
      <Card className="overflow-hidden">
        <AnswerHeader answer={student} />
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-muted">
                <th className="px-4 py-2 font-medium">Field</th>
                <th className="px-4 py-2 font-medium">Student&apos;s value</th>
                <th className="px-3 py-2 text-center font-medium">Checker</th>
                {hasKey && <th className="px-3 py-2 text-center font-medium">Matches key</th>}
              </tr>
            </thead>
            <tbody>
              {student.fields.map((field) => (
                <tr key={field.field} className="border-b border-line/60 last:border-0">
                  <td className="whitespace-nowrap px-4 py-2 text-muted">{FIELD_NAMES[field.field]}</td>
                  <td className="px-4 py-2 font-mono text-xs text-ink">
                    <span className="break-all">{formatValue(student.extraction, field.field)}</span>
                    {!field.checker_passed && field.reason && (
                      <span className="mt-0.5 block font-sans text-[11px] text-bad">{field.reason}</span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-center">
                    <Mark ok={field.checker_passed} label="Checker passed" />
                  </td>
                  {hasKey && (
                    <td className="px-3 py-2 text-center">
                      <Mark ok={field.correct} label="Matches the answer key" />
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <details className="border-t border-line px-4 py-3 text-sm">
          <summary className="cursor-pointer text-muted hover:text-ink">Raw JSON</summary>
          <pre className="mt-3 max-h-80 overflow-auto rounded-lg bg-surface-2 p-3 font-mono text-[11px] text-ink">
            {prettyJson(student.output)}
          </pre>
        </details>
      </Card>

      {result.comparisons.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2">
          {result.comparisons.map((answer) => (
            <ComparisonCard key={answer.model} answer={answer} />
          ))}
        </div>
      )}
      {!hasKey && (
        <p className="text-xs text-muted">
          Pasted text has no answer key, so only the checker&apos;s verdict is shown. The checker never sees the key
          anyway: it checks GSTIN check digits, tax arithmetic and that values appear in the text.
        </p>
      )}
    </div>
  );
}

function AnswerHeader({ answer }: { answer: ModelAnswer }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
      <div>
        <p className="text-sm font-medium text-ink">{answer.label}</p>
        <p className="mt-0.5 font-mono text-[11px] text-muted">
          {(answer.latency_ms / 1000).toFixed(1)} s · ${answer.cost_usd.toFixed(4)}
          {answer.cached ? " · saved answer" : " · live"}
        </p>
      </div>
      <span
        className={`rounded-full px-2.5 py-1 text-xs font-medium ${
          answer.passed ? "bg-good/15 text-good" : "bg-bad/10 text-bad"
        }`}
      >
        {answer.passed ? "Checker passed: would be served" : "Checker failed: falls back to big model"}
      </span>
    </div>
  );
}

function ComparisonCard({ answer }: { answer: ModelAnswer }) {
  const right = answer.fields.filter((field) => field.correct).length;
  const wrong = answer.fields.filter((field) => field.correct === false);
  return (
    <Card className="p-4">
      <p className="text-sm font-medium text-ink">{answer.label}</p>
      <p className="mt-0.5 font-mono text-[11px] text-muted">
        {(answer.latency_ms / 1000).toFixed(1)} s · ${answer.cost_usd.toFixed(4)} · saved answer from the eval
      </p>
      <p className="mt-3 font-mono text-2xl font-semibold tabular-nums text-ink">
        {right}
        <span className="text-base text-muted">/{answer.fields.length} fields right</span>
      </p>
      <p className="mt-1 text-xs text-muted">Checker {answer.passed ? "passed" : "failed"}</p>
      {wrong.length > 0 && (
        <p className="mt-2 text-xs text-bad">Wrong: {wrong.map((field) => FIELD_NAMES[field.field]).join(", ")}</p>
      )}
    </Card>
  );
}

function prettyJson(text: string): string {
  try {
    return JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    return text;
  }
}
