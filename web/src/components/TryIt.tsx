"use client";

import { useEffect, useRef, useState } from "react";
import { fetchJson, seconds, type SampleSummary, type TryResult } from "@/lib/api";
import { readPartial, runLive } from "@/lib/liveAnswer";
import { apiErrorMessage, useApi } from "@/lib/useApi";
import { Fields, Verdict } from "./Answer";
import { ArrowIcon, BackArrowIcon } from "./Icons";

const MAX_CHARACTERS = 4000; // The API refuses more: it would not fit the small model's memory.
const PASTED = "pasted";

// Read a sample or pasted invoice: the saved answer shows at once, and a live run fills in as it is written.
export function TryIt() {
  const samples = useApi<SampleSummary[]>("/api/samples");
  const list = samples.status === "ready" ? samples.data : [];
  const [index, setIndex] = useState(0);
  const [isPasting, setIsPasting] = useState(false);
  const [draft, setDraft] = useState<string | null>(null);
  const [results, setResults] = useState<Record<string, TryResult>>({});
  const [written, setWritten] = useState<string | null>(null);
  const [startedAt, setStartedAt] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const run = useRef<AbortController | null>(null);

  const sample = list[index] ?? null;
  const running = written !== null;
  const elapsed = useElapsed(running, startedAt);
  const result = results[isPasting ? PASTED : (sample?.id ?? "")] ?? null;
  const pasted = draft ?? sample?.text ?? "";
  const failure = list.findIndex((item) => item.known_failure);

  const sampleId = sample?.id;
  useEffect(() => {
    if (!sampleId) return;
    let cancelled = false;
    fetchJson<TryResult>("/api/try", { sample_id: sampleId })
      .then((data) => {
        if (data && !cancelled) setResults((previous) => ({ [sampleId]: data, ...previous }));
      })
      .catch((caught: Error) => {
        if (!cancelled) setError(apiErrorMessage(caught));
      });
    return () => {
      cancelled = true;
    };
  }, [sampleId]);

  // Leaving the page stops the run, so the server is free for the next visitor.
  useEffect(() => () => run.current?.abort(), []);

  function stop() {
    run.current?.abort();
    run.current = null;
    setWritten(null);
    setError(null);
  }

  function show(next: number, pasting = false) {
    stop();
    setIndex(next);
    setIsPasting(pasting);
  }

  async function start() {
    const controller = new AbortController();
    const key = isPasting ? PASTED : sample!.id;
    run.current = controller;
    setError(null);
    setWritten("");
    setStartedAt(Date.now());
    try {
      const body = isPasting ? { text: pasted } : { sample_id: key };
      const data = await runLive(body, setWritten, controller.signal);
      setResults((previous) => ({ ...previous, [key]: data }));
    } catch (caught) {
      if (controller.signal.aborted) return;
      setError(apiErrorMessage(caught as Error));
    }
    setWritten(null);
  }

  return (
    <div className="overflow-hidden rounded-3xl border border-white/10 bg-white/[0.02]">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-b border-white/10 px-5 py-3 sm:px-6">
        <div className="flex gap-5 text-[15px]">
          <Tab isOpen={!isPasting} onClick={() => show(index)}>
            Samples
          </Tab>
          <Tab isOpen={isPasting} onClick={() => show(index, true)}>
            Paste your own
          </Tab>
        </div>
        {!isPasting && list.length > 1 && (
          <div className="flex items-center gap-1">
            {failure >= 0 && failure !== index && (
              <button
                type="button"
                onClick={() => show(failure)}
                className="mr-3 py-2 text-[14px] text-text/60 underline decoration-white/25 underline-offset-4 hover:text-text"
              >
                Show one it gets wrong
              </button>
            )}
            <span className="mr-2 text-[14px] text-text/60 tabular-nums">
              {index + 1} of {list.length}
            </span>
            <IconButton label="Previous invoice" onClick={() => show((index - 1 + list.length) % list.length)}>
              <BackArrowIcon />
            </IconButton>
            <IconButton label="Next invoice" onClick={() => show((index + 1) % list.length)}>
              <ArrowIcon />
            </IconButton>
          </div>
        )}
      </div>

      <div className="grid md:grid-cols-2">
        <div className="flex min-h-[16rem] flex-col border-b border-white/10 px-5 py-5 sm:px-6 md:border-r md:border-b-0">
          {isPasting ? (
            <>
              <label htmlFor="pasted" className="text-[14px] leading-6 text-pretty text-text/60">
                Paste an invoice, or change a number in this one and see if the checker notices. The text goes to the
                demo server and is not saved.
              </label>
              <textarea
                id="pasted"
                value={pasted}
                onChange={(event) => setDraft(event.target.value)}
                maxLength={MAX_CHARACTERS}
                disabled={running}
                spellCheck={false}
                className="mt-3 min-h-[22rem] flex-1 resize-none rounded-xl border border-white/10 bg-black/30 p-4 font-mono text-[12.5px] leading-6 text-text/85 disabled:opacity-60"
              />
            </>
          ) : samples.status === "ready" && sample ? (
            <>
              <p className="text-[14px] leading-6 text-text/60">
                {sample.known_failure
                  ? "A wholesale discount invoice, a style it has never been taught."
                  : "A layout it never trained on."}
              </p>
              <pre
                tabIndex={0}
                className="mt-3 max-h-[34rem] overflow-auto font-mono text-[12.5px] leading-6 whitespace-pre-wrap text-text/80"
              >
                {sample.text}
              </pre>
            </>
          ) : (
            <p className="text-[15px] leading-6 text-text/60">
              {samples.status === "loading" && "Loading invoices…"}
              {samples.status === "error" && samples.message}
              {(samples.status === "empty" || samples.status === "ready") && "No sample invoices exported yet."}
            </p>
          )}
        </div>

        <div className="flex flex-col px-5 md:min-h-[38rem] py-5 sm:px-6">
          <div className="md:min-h-[5.5rem]" aria-live="polite">
            {error && <p className="text-[15px] leading-6 text-text/75">{error}</p>}
            {!error && running && <Progress hasStarted={written !== ""} elapsed={elapsed} />}
            {!error && !running && result && <Verdict result={result} />}
            {!error && !running && !result && isPasting && (
              <p className="text-[15px] leading-6 text-pretty text-text/65">
                Only the 2B model and the checker run on your text. The big model is never called from this page.
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={running ? stop : start}
            disabled={!running && (isPasting ? !pasted.trim() : !sample)}
            className={`mt-4 self-start rounded-full px-6 py-3 text-[15px] font-medium transition-opacity disabled:opacity-40 ${
              running ? "border border-white/20 hover:border-white/40" : "bg-text text-bg hover:opacity-85"
            }`}
          >
            {running ? "Stop" : isPasting ? "Read this invoice" : "Run it live"}
          </button>
          {(running || result) && (
            <div className="mt-5">
              <Fields
                answer={running ? readPartial(written) : (result?.student.extraction ?? {})}
                checks={running ? null : (result?.student.fields ?? [])}
              />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Progress({ hasStarted, elapsed }: { hasStarted: boolean; elapsed: number }) {
  return (
    <div>
      <p className="text-[20px] font-medium tracking-tight">
        {hasStarted ? "Writing the answer" : "Reading the invoice"}
        <span aria-hidden className="ml-3 text-[15px] font-normal text-text/60 tabular-nums">
          {seconds(elapsed)}
        </span>
      </p>
      <p className="mt-2 text-[15px] leading-6 text-pretty text-text/65">
        This demo runs on a small server with no GPU, so it takes a minute or two. The checker looks at the answer once
        it is finished.
      </p>
    </div>
  );
}

function Tab({ isOpen, onClick, children }: { isOpen: boolean; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      aria-pressed={isOpen}
      onClick={onClick}
      className={`py-2 transition-colors ${isOpen ? "text-text" : "text-text/55 hover:text-text"}`}
    >
      {children}
    </button>
  );
}

function IconButton({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      className="grid size-10 place-items-center rounded-full border border-white/10 text-text/70 transition-colors hover:border-white/25 hover:text-text"
    >
      {children}
    </button>
  );
}

// Milliseconds since the run started, updated ten times a second while it runs.
function useElapsed(active: boolean, startedAt: number): number {
  const [now, setNow] = useState(0);
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => setNow(Date.now()), 100);
    return () => clearInterval(timer);
  }, [active]);
  return Math.max(0, now - startedAt);
}
