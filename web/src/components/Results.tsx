"use client";

import Link from "next/link";
import { costPerThousand, pct, type DemoReport, type ModelScore, type RouterStats } from "@/lib/api";
import { useApi } from "@/lib/useApi";

// The report card on the home page: the share of invoices each model gets completely right.
export function Results() {
  const report = useApi<DemoReport>("/api/report/latest");
  const replay = useApi<RouterStats>("/api/router/stats");
  if (report.status === "loading") {
    return <div role="status" aria-label="Loading results" className="mt-10 h-[22rem] animate-pulse rounded-3xl bg-white/[0.03] motion-reduce:animate-none" />;
  }
  if (report.status !== "ready") {
    return (
      <p className="mt-6 text-[16px] leading-7 text-text/60">
        {report.status === "error" ? report.message : "No report card yet."}
      </p>
    );
  }

  const { scores, go_live } = report.data.report;
  const find = (name?: string) => scores.find((score) => score.model === name);
  const student = find(go_live?.model);
  const big = find("gemini");
  const rows: [string, ModelScore | undefined][] = [
    ["Our 2B model, trained", student],
    ["Gemini 3.1 Flash-Lite", big],
    ["Its 9B teacher", find("qwen-9b")],
    ["Same 2B model, untrained", find("qwen-2b")],
    ["Rules only, no model", find("regex")],
  ];
  return (
    <>
      {student && big && (
        <p className="mt-4 max-w-2xl text-[17px] leading-7 text-pretty text-text/60">
          On {student.invoices_scored} invoices in layouts it never saw, the trained model got all 11 fields right{" "}
          {pct(student.fully_correct_rate)} of the time. Gemini scored {pct(big.fully_correct_rate)}.
        </p>
      )}
      <table className="mt-10 w-full text-left text-[15px] tabular-nums sm:text-[16px]">
        <thead className="text-[14px] text-text/60">
          <tr className="border-b border-white/10">
            <th className="py-3 pr-4 font-normal">Model</th>
            <th className="hidden w-[42%] py-3 font-normal sm:table-cell">Invoices fully right</th>
            <th className="py-3 text-right font-normal">
              <span className="sm:hidden">Fully right</span>
            </th>
            <th className="py-3 pl-4 text-right font-normal">Per 1,000 calls</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, score]) => score && <Row key={name} name={name} score={score} isOurs={score === student} />)}
        </tbody>
      </table>
      <div className="mt-6 max-w-2xl space-y-3 text-[15px] leading-6 text-pretty text-text/60">
        {replay.status === "ready" && (
          <p>
            Then {replay.data.requests.toLocaleString("en-IN")} new invoices went to both models side by side.{" "}
            {pct(replay.data.agreement_rate)} of the small model&apos;s answers matched Gemini&apos;s on every field, and
            the checker rejected {pct(replay.data.fallback_rate)}.
          </p>
        )}
        <p>
          Treat this as a best case: the invoices are synthetic, and two fixes came from studying mistakes on this exam.
          The price leaves out the server you run the small model on.{" "}
          <Link href="/console#models" className="text-text/85 underline decoration-white/25 underline-offset-4 hover:text-text">
            See every version, including the ones that failed
          </Link>
          .
        </p>
      </div>
    </>
  );
}

function Row({ name, score, isOurs }: { name: string; score: ModelScore; isOurs: boolean }) {
  const cost = costPerThousand(score);
  return (
    <tr className={`border-b border-white/10 ${isOurs ? "text-text" : "text-text/75"}`}>
      <th scope="row" className={`py-4 pr-4 ${isOurs ? "font-medium" : "font-normal"}`}>
        {name}
      </th>
      <td className="hidden py-4 sm:table-cell">
        <span className="block h-2 rounded-full bg-white/[0.06]" aria-hidden>
          <span
            className={`block h-full rounded-full ${isOurs ? "bg-[#7ca6f5]" : "bg-text/45"}`}
            style={{ width: `${score.fully_correct_rate * 100}%` }}
          />
        </span>
      </td>
      <td className="py-4 pl-4 text-right">{pct(score.fully_correct_rate)}</td>
      <td className="py-4 pl-4 text-right">{cost === 0 ? "$0" : `$${cost.toFixed(2)}`}</td>
    </tr>
  );
}
