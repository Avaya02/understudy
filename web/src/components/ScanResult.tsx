"use client";

import { pct, type ScanReport, type ScanStep } from "@/lib/api";
import { useApi } from "@/lib/useApi";

// A log has no names for an agent's steps, only their instructions. These are the example agent's.
const STEP_NAMES: [string, string][] = [
  ["The trained job", "Read the invoice"],
  ["You file supplier invoices", "File it under a category"],
  ["You write short notes", "Write the reviewer a note"],
];

const VERDICTS: Record<ScanStep["fit"], string> = {
  "good fit": "Good fit",
  maybe: "Maybe",
  "too few calls": "Too few calls to tell",
  "keep the big model": "Keep the big model",
  "has a student": "Already replaced",
};

export function ScanResult() {
  const scan = useApi<ScanReport>("/api/scan");
  if (scan.status === "loading") {
    return <div role="status" aria-label="Loading the scan" className="h-64 animate-pulse rounded-3xl bg-white/[0.03] motion-reduce:animate-none" />;
  }
  if (scan.status !== "ready") {
    return <p className="text-[16px] leading-7 text-text/60">{scan.status === "error" ? scan.message : "No scan yet."}</p>;
  }
  return (
    <div>
      <ol className="divide-y divide-white/10 border-y border-white/10">
        {scan.data.steps.map((step) => (
          <li key={step.name} className="py-5">
            <div className="flex items-baseline justify-between gap-6">
              <h3 className="text-[17px] font-medium">{stepName(step.name)}</h3>
              <p className="shrink-0 text-[15px] text-text/75 tabular-nums">{pct(step.cost_share, 0)} of the bill</p>
            </div>
            <p className="mt-1.5 text-[16px] leading-7 text-pretty text-text/60">
              <span className={step.fit === "good fit" ? "text-text" : undefined}>{VERDICTS[step.fit]}.</span> {step.reason}
            </p>
          </li>
        ))}
      </ol>
      <p className="mt-4 text-[14px] leading-6 text-text/60">From {scan.data.calls} calls the example agent made.</p>
    </div>
  );
}

function stepName(name: string): string {
  return STEP_NAMES.find(([start]) => name.startsWith(start))?.[1] ?? name;
}
