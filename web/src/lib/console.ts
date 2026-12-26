// Shapes returned by GET /api/console (src/understudy/console/schemas.py), and how to name things.
import { FIELD_NAMES, type GoLiveVerdict, type RouterStats } from "./api";

export type SetScore = { invoices: number; fully_right: number; checker_pass: number };

export type ModelRow = {
  name: string;
  label: string;
  is_live: boolean;
  cost_per_thousand: number;
  scores: Record<string, SetScore>;
};

export type RunStep = { name: string; offset_ms: number; duration_ms: number; is_model_call: boolean };

export type AgentRun = {
  id: string;
  invoice_id: string;
  started_at: string;
  duration_ms: number;
  decision: string;
  problems: string[];
  category?: string;
  review_note?: string;
  answered_by: string;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  steps: RunStep[];
  input_text: string;
  output: string;
};

export type FailedField = { field: string; value: unknown; expected: unknown; reason: string };

export type FailureExample = { invoice_id: string; layout_id: string; text: string; fields: FailedField[] };

export type Cluster = {
  slug: string;
  name: string;
  description: string;
  answers: number;
  failed_fields: Record<string, number>;
  layouts: Record<string, number>;
  invoice_ids: string[];
};

export type FailureGroup = { set_name: string; model: string; cluster: Cluster; examples: FailureExample[] };

export type GateVerdict = {
  current: string;
  candidate: string;
  lines: { set_name: string; invoices: number; current: number; candidate: number; passed: boolean }[];
  go_live: GoLiveVerdict;
  passed: boolean;
};

export type ImproveRun = {
  current: string;
  candidate: string;
  traffic: number;
  rejected: number;
  clusters: Cluster[];
  gpu_minutes: number;
  gpu_cost_usd: number;
  train_examples: number;
  train_examples_from_traffic: number;
};

export type Alert = {
  created_at: string;
  kind: "tripped" | "cleared";
  student: string;
  pass_rate: number | null;
  minimum: number;
  answers: number;
};

export type ConsoleData = {
  created_at: string;
  student: string;
  big_model: string;
  exam_name: string;
  set_names: string[];
  models: ModelRow[];
  replay: RouterStats | null;
  runs: AgentRun[];
  failures: FailureGroup[];
  gates: GateVerdict[];
  improve_runs: ImproveRun[];
  alerts: Alert[];
  alert_note?: string;
};

const NAMES: Record<string, string> = {
  regex: "Regex rules",
  "qwen-2b": "Base 2B",
  "qwen-9b": "Teacher 9B",
  gemini: "Gemini",
};

// "student" is version 1, "student-v3" is version 3. Anything else is not a student.
export function studentVersion(name: string): number | null {
  const match = /^student(?:-v(\d+))?$/.exec(name);
  return match ? Number(match[1] ?? 1) : null;
}

export function modelName(name: string): string {
  const version = studentVersion(name);
  return version ? `Student v${version}` : (NAMES[name] ?? name);
}

export function setName(data: ConsoleData, name: string): string {
  if (name === data.exam_name) return "Today's exam";
  if (name === "frozen/exam-v1") return "First exam, frozen";
  return problems(data).find((problem) => problem.sets.includes(name))?.name ?? name;
}

/** Failure groups that are really one problem: the same student failing on the same invoice style. */
export type Problem = {
  key: string;
  model: string;
  name: string;
  description: string;
  answers: number;
  tests: number;
  layout: string;
  sets: string[];
  examples: FailureExample[];
};

export function problems(data: ConsoleData): Problem[] {
  const byStyle = new Map<string, FailureGroup[]>();
  for (const group of data.failures) {
    const [layout] = Object.entries(group.cluster.layouts).sort((a, b) => b[1] - a[1])[0] ?? [""];
    const key = `${group.model} ${layout}`;
    byStyle.set(key, [...(byStyle.get(key) ?? []), group]);
  }
  return [...byStyle].map(([key, groups]) => {
    // The biggest group is the clearest description of the problem.
    const main = [...groups].sort((a, b) => b.cluster.answers - a.cluster.answers)[0];
    return {
      key,
      model: main.model,
      name: main.cluster.name,
      description: main.cluster.description,
      answers: groups.reduce((sum, group) => sum + group.cluster.answers, 0),
      tests: groups.reduce((sum, group) => sum + group.cluster.invoice_ids.length, 0),
      layout: key.split(" ")[1],
      sets: groups.map((group) => group.set_name),
      examples: main.examples,
    };
  });
}

export type GateLine = GateVerdict["lines"][number];

/** A gate's lines, with the tests that came from one problem added together. */
export function gateLines(data: ConsoleData, gate: GateVerdict): GateLine[] {
  const merged = new Map<string, GateLine[]>();
  for (const line of gate.lines) {
    const name = setName(data, line.set_name);
    merged.set(name, [...(merged.get(name) ?? []), line]);
  }
  return [...merged].map(([name, lines]) => {
    const invoices = lines.reduce((sum, line) => sum + line.invoices, 0);
    const share = (who: "current" | "candidate") =>
      lines.reduce((sum, line) => sum + line[who] * line.invoices, 0) / invoices;
    return {
      set_name: name,
      invoices,
      current: share("current"),
      candidate: share("candidate"),
      passed: lines.every((line) => line.passed),
    };
  });
}

/** One column per exam, and one for all the tests made from the same student's failures. */
export function testColumns(data: ConsoleData): { title: string; sets: string[] }[] {
  const mined = new Map<string, string[]>();
  for (const { model, set_name } of data.failures) mined.set(model, [...(mined.get(model) ?? []), set_name]);
  const exams = data.set_names.filter((name) => !data.failures.some((failure) => failure.set_name === name));
  return [
    ...exams.map((name) => ({ title: setName(data, name), sets: [name] })),
    ...[...mined].map(([model, sets]) => ({ title: `${modelName(model)}'s mistakes`, sets })),
  ];
}

/** The share of invoices fully right across some tests, or null if any was not taken. */
export function shareRight(model: ModelRow, sets: string[]): number | null {
  const scores = sets.map((name) => model.scores[name]);
  if (scores.some((score) => !score)) return null;
  const invoices = scores.reduce((sum, score) => sum + score.invoices, 0);
  return scores.reduce((sum, score) => sum + score.fully_right * score.invoices, 0) / invoices;
}

export function fieldName(field: string): string {
  return (FIELD_NAMES as Record<string, string>)[field] ?? field;
}

export function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}
