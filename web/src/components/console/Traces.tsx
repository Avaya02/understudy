"use client";

import { useState } from "react";
import { dollars, seconds } from "@/lib/api";
import { modelName, shortDate, type AgentRun, type ConsoleData } from "@/lib/console";
import { Command, Empty, Status } from "./parts";

const STEP_NAMES: Record<string, string> = {
  extract: "Read the invoice",
  validate: "Check the numbers",
  categorize: "Pick a category",
  write_note: "Write a note",
  approve: "Approve",
  review: "Send to a person",
};

export function Traces({ data }: { data: ConsoleData }) {
  const [openId, setOpenId] = useState(data.runs[0]?.id);
  const run = data.runs.find((candidate) => candidate.id === openId);
  if (!run) {
    return (
      <Empty>
        No agent runs yet. Start the router, then run <Command>understudy agent --count 20</Command>.
      </Empty>
    );
  }
  const approved = data.runs.filter((item) => item.decision === "approved").length;
  return (
    <>
      <p className="max-w-2xl text-[15px] leading-6 text-pretty text-text/60">
        The example agent reads an invoice and checks it. If all is well, it files the invoice and approves it. If not,
        it writes a note and asks a person. It approved {approved} of the last {data.runs.length}.
      </p>
      <div className="mt-6 grid gap-8 lg:grid-cols-[19rem_minmax(0,1fr)] lg:gap-10">
        <ul className="max-h-72 overflow-y-auto border-y border-white/10 lg:max-h-[46rem]" aria-label="Agent runs">
          {data.runs.map((item) => (
            <li key={item.id} className="border-b border-white/10 last:border-b-0">
              <button
                type="button"
                onClick={() => setOpenId(item.id)}
                aria-pressed={item.id === run.id}
                className={`block w-full px-3 py-3 text-left text-[15px] transition-colors ${
                  item.id === run.id ? "bg-white/[0.07]" : "hover:bg-white/[0.03]"
                }`}
              >
                <Decision run={item} />
                <span className="mt-1 block pl-4 text-[13px] text-text/60">
                  {invoiceNumber(item)}, read by {modelName(item.answered_by)}
                </span>
              </button>
            </li>
          ))}
        </ul>
        <RunDetail run={run} />
      </div>
    </>
  );
}

function Decision({ run }: { run: AgentRun }) {
  const isApproved = run.decision === "approved";
  return <Status tone={isApproved ? "good" : "bad"}>{isApproved ? "Approved" : "Sent to a person"}</Status>;
}

function RunDetail({ run }: { run: AgentRun }) {
  return (
    <article className="min-w-0">
      <h2 className="text-[21px] font-medium tracking-tight">
        <Decision run={run} />
      </h2>
      <p className="mt-2 text-[15px] leading-6 text-text/60 tabular-nums">
        Read by {modelName(run.answered_by)} on {shortDate(run.started_at)}. {seconds(run.duration_ms)},{" "}
        {dollars(run.cost_usd)}, {run.input_tokens.toLocaleString("en-IN")} tokens in and {run.output_tokens} out.
      </p>
      {run.category && <p className="mt-5 text-[15px] leading-6">Filed under {run.category}.</p>}
      {run.problems.length > 0 && (
        <ul className="mt-5 space-y-2 text-[15px] leading-6">
          {run.problems.map((problem) => (
            <li key={problem} className="break-words">
              {problem}
            </li>
          ))}
        </ul>
      )}
      {run.review_note && (
        <div className="mt-5 max-w-2xl text-[15px] leading-6">
          <h3 className="text-text/60">The note it wrote for the reviewer</h3>
          <p className="mt-1 whitespace-pre-line">{run.review_note}</p>
        </div>
      )}
      <Timeline run={run} />
      <div className="mt-8 grid gap-6 xl:grid-cols-2">
        <Text title="What it read" text={run.input_text} />
        <Text title="What the model answered" text={prettyJson(run.output)} />
      </div>
    </article>
  );
}

function Timeline({ run }: { run: AgentRun }) {
  const total = Math.max(run.duration_ms, 1);
  return (
    <ol className="mt-6 border-y border-white/10 py-2">
      {run.steps.map((step, index) => (
        <li key={index} className="grid grid-cols-[9.5rem_1fr_4rem] items-center gap-4 py-2 text-[14px]">
          <span className={step.is_model_call ? "pl-4 text-text/60" : ""}>
            {step.is_model_call ? "asks a model" : (STEP_NAMES[step.name] ?? step.name)}
          </span>
          <span className="relative h-2 rounded-full bg-white/[0.05]" aria-hidden>
            <span
              className={`absolute inset-y-0 min-w-1 rounded-full ${step.is_model_call ? "bg-[#7ca6f5]" : "bg-text/70"}`}
              style={{ left: `min(${(step.offset_ms / total) * 100}%, calc(100% - 4px))`, width: `${(step.duration_ms / total) * 100}%` }}
            />
          </span>
          <span className="text-right text-text/60 tabular-nums">
            {step.duration_ms < 100 ? `${step.duration_ms} ms` : seconds(step.duration_ms)}
          </span>
        </li>
      ))}
    </ol>
  );
}

function Text({ title, text }: { title: string; text: string }) {
  return (
    <div className="min-w-0">
      <h3 className="text-[15px] font-medium">{title}</h3>
      <pre tabIndex={0} className="mt-3 max-h-96 overflow-auto rounded-xl bg-black/40 p-4 font-mono text-[12px] leading-5 whitespace-pre-wrap text-text/75">
        {text}
      </pre>
    </div>
  );
}

function invoiceNumber(run: AgentRun): string {
  return /"invoice_number":\s*"([^"]+)"/.exec(run.output)?.[1] ?? run.invoice_id;
}

function prettyJson(text: string): string {
  try {
    return JSON.stringify(JSON.parse(text.slice(text.indexOf("{"), text.lastIndexOf("}") + 1)), null, 2);
  } catch {
    return text;
  }
}
