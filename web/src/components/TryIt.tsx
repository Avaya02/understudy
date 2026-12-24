"use client";

import { useEffect, useState } from "react";
import { FIELD_NAMES, fetchJson, seconds, serial, type SampleSummary, type TryResult } from "@/lib/api";
import { apiErrorMessage, useApi } from "@/lib/useApi";
import { ArrowIcon, BackArrowIcon } from "./Icons";

// Pick a held-out sample, run the student on it, and say in one line what the router would do.
export function TryIt() {
  const samples = useApi<SampleSummary[]>("/api/samples");
  const [index, setIndex] = useState(0);
  const [results, setResults] = useState<Record<string, TryResult>>({});
  const [running, setRunning] = useState(false);
  const [startedAt, setStartedAt] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const now = useClock(running);

  const list = samples.status === "ready" ? samples.data : [];
  const sample = list.length > 0 ? list[index % list.length] : null;
  const result = sample ? (results[sample.id] ?? null) : null;

  // The first run shows the saved answer at once. After that, a run is live.
  const live = result !== null;

  async function run() {
    if (!sample || running) return;
    setRunning(true);
    setStartedAt(Date.now());
    setError(null);
    try {
      const data = await fetchJson<TryResult>("/api/try", { sample_id: sample.id, live });
      if (data) setResults((previous) => ({ ...previous, [sample.id]: data }));
    } catch (caught) {
      setError(apiErrorMessage(caught as Error));
    } finally {
      setRunning(false);
    }
  }

  function step(by: number) {
    setError(null);
    setIndex((current) => (current + by + list.length) % list.length);
  }

  return (
    <div className="overflow-hidden rounded-3xl border border-white/10 bg-white/[0.02]">
      <div className="flex items-center justify-between gap-4 border-b border-white/10 px-5 py-3 sm:px-6">
        <p className="text-[15px] text-text/60">
          {sample ? (
            <>
              Invoice <span className="text-text">{serial(sample.id).replace("No. ", "")}</span>, a layout it never
              trained on
            </>
          ) : (
            "Sample invoice"
          )}
        </p>
        <div className="flex gap-1">
          <IconButton label="Previous invoice" onClick={() => step(-1)} disabled={list.length < 2 || running}>
            <BackArrowIcon />
          </IconButton>
          <IconButton label="Next invoice" onClick={() => step(1)} disabled={list.length < 2 || running}>
            <ArrowIcon />
          </IconButton>
        </div>
      </div>

      <div className="grid md:grid-cols-2">
        <div className="max-h-[22rem] min-h-[14rem] overflow-auto border-b border-white/10 px-5 py-5 sm:px-6 md:border-r md:border-b-0">
          {samples.status === "loading" && <p className="text-[15px] text-text/50">Loading invoices…</p>}
          {samples.status === "error" && <p className="text-[15px] text-text/60">{samples.message}</p>}
          {samples.status === "empty" && <p className="text-[15px] text-text/60">No sample invoices exported yet.</p>}
          {sample && (
            <pre className="font-mono text-[12.5px] leading-6 whitespace-pre-wrap text-text/75">{sample.text}</pre>
          )}
        </div>

        <div className="flex min-h-[14rem] flex-col justify-between gap-8 px-5 py-6 sm:px-6">
          <Verdict result={result} running={running} elapsedMs={Math.max(0, now - startedAt)} error={error} />
          <button
            type="button"
            onClick={run}
            disabled={!sample || running}
            className="self-start rounded-full bg-text px-6 py-3 text-[15px] font-medium text-bg transition-opacity hover:opacity-85 disabled:opacity-40"
          >
            {running ? "Reading…" : result ? "Run it live now" : "Run the 2B model"}
          </button>
        </div>
      </div>
    </div>
  );
}

function Verdict({
  result,
  running,
  elapsedMs,
  error,
}: {
  result: TryResult | null;
  running: boolean;
  elapsedMs: number;
  error: string | null;
}) {
  if (error) return <p className="text-[16px] leading-7 text-text/70">{error}</p>;
  if (running) {
    return (
      <p className="text-[16px] leading-7 text-text/70">
        The 2B model is reading the invoice on a small server with no GPU, so give it a minute or two… {seconds(elapsedMs)}
      </p>
    );
  }
  if (!result) {
    return (
      <p className="text-[16px] leading-7 text-text/60">
        Run the small model on this invoice. A checker reviews its answer before anything is served.
      </p>
    );
  }

  const student = result.student;
  const flagged = student.fields.filter((field) => !field.checker_passed);
  const missed = student.fields.filter((field) => field.checker_passed && field.correct === false);
  return (
    <div>
      <p className="flex items-center gap-2.5 text-[22px] font-medium tracking-tight">
        <span className={`size-2 rounded-full ${student.passed ? "bg-emerald-400" : "bg-amber-400"}`} />
        {student.passed ? "Answered by the 2B model" : "Handed to the big model"}
      </p>
      <p className="mt-3 text-[16px] leading-7 text-text/65">
        {student.passed
          ? `Every field passed the checker, so the small model's answer is served. ${
              student.cached ? "This answer is saved from its exam. Run it live to watch it work." : `It took ${seconds(student.latency_ms)}, live.`
            }`
          : `The checker caught a problem in ${flagged.map((field) => FIELD_NAMES[field.field]).join(", ")}: ${flagged[0]?.reason ?? "invalid answer"}. So the router hands this one to the big model instead.`}
        {missed.length > 0 && ` The answer key shows ${FIELD_NAMES[missed[0].field]} is wrong; the checker missed it.`}
      </p>
      <details className="mt-4 text-[14px] text-text/50">
        <summary className="cursor-pointer hover:text-text/80">Show the JSON</summary>
        <pre className="mt-3 max-h-60 overflow-auto rounded-xl bg-black/40 p-4 font-mono text-[12px] leading-5 text-text/75">
          {prettyJson(student.output)}
        </pre>
      </details>
    </div>
  );
}

function IconButton({
  label,
  onClick,
  disabled,
  children,
}: {
  label: string;
  onClick: () => void;
  disabled: boolean;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
      className="grid size-9 place-items-center rounded-full border border-white/10 text-text/70 transition-colors hover:border-white/25 hover:text-text disabled:opacity-30"
    >
      {children}
    </button>
  );
}

function prettyJson(text: string): string {
  try {
    return JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    return text;
  }
}

// Ticks every 100 ms while active, so the wait shows a live timer.
function useClock(active: boolean): number {
  const [now, setNow] = useState(0);
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => setNow(Date.now()), 100);
    return () => clearInterval(timer);
  }, [active]);
  return now;
}
