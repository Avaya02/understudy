// Shapes returned by the Python API (src/understudy/router/schemas.py and schemas.py).

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type LineItem = {
  description: string;
  hsn_code: string;
  quantity: string;
  unit_price: string;
  gst_rate: string;
  taxable_value: string;
};

export type Extraction = {
  invoice_number: string;
  invoice_date: string;
  seller_gstin: string;
  buyer_gstin: string | null;
  place_of_supply: string;
  line_items: LineItem[];
  taxable_total: string;
  cgst: string;
  sgst: string;
  igst: string;
  grand_total: string;
};

export type FieldResult = {
  field: keyof Extraction;
  checker_passed: boolean;
  reason: string;
  correct: boolean | null;
};

export type ModelAnswer = {
  label: string;
  model: string;
  output: string;
  extraction: Extraction | null;
  fields: FieldResult[];
  passed: boolean;
  latency_ms: number;
  cost_usd: number;
  cached: boolean;
};

export type SampleSummary = { id: string; layout_id: string; text: string; known_failure?: boolean };

export type TryResult = {
  text: string;
  student: ModelAnswer;
  comparisons: ModelAnswer[];
  answer: Extraction | null;
};

export type ModelScore = {
  model: string;
  invoices_scored: number;
  overall_accuracy: number;
  field_accuracy: Record<string, number>;
  mean_latency_ms: number;
  cost_usd: number;
  fully_correct_rate: number;
  checker_pass_rate: number;
  checker_precision: number;
};

export type GoLiveCheck = { name: string; value: number; minimum: number; passed: boolean };

export type GoLiveVerdict = { model: string; checks: GoLiveCheck[]; passed: boolean };

export type Report = {
  run_id: string;
  created_at: string;
  scores: ModelScore[];
  total_cost_usd: number;
  go_live: GoLiveVerdict | null;
};

export type DemoReport = { report: Report; labels: Record<string, string> };

export type RouterStats = {
  run_id: string;
  created_at: string;
  mode: "off" | "shadow" | "canary" | "full";
  requests: number;
  errors: number;
  student_served_rate: number;
  fallback_rate: number;
  agreement_rate: number | null;
  field_agreement: number | null;
  served_correct_rate: number | null;
  mean_latency_ms: number;
  total_cost_usd: number;
};

export type ScanStep = {
  name: string;
  calls: number;
  cost_usd: number;
  cost_share: number;
  fit: "good fit" | "maybe" | "too few calls" | "keep the big model" | "has a student";
  reason: string;
};

export type ScanReport = { created_at: string; calls: number; cost_usd: number; steps: ScanStep[] };

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

// GET or POST JSON. A 404 resolves to null so "nothing yet" can show an empty state.
export async function fetchJson<T>(path: string, body?: unknown): Promise<T | null> {
  const response = await fetch(`${API_URL}${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? undefined : { "content-type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 404 && body === undefined) return null;
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    const message = typeof detail?.detail === "string" ? detail.detail : `Request failed (${response.status})`;
    throw new ApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export const FIELD_NAMES: Record<keyof Extraction, string> = {
  invoice_number: "Invoice number",
  invoice_date: "Invoice date",
  seller_gstin: "Seller GSTIN",
  buyer_gstin: "Buyer GSTIN",
  place_of_supply: "Place of supply",
  line_items: "Line items",
  taxable_total: "Taxable total",
  cgst: "CGST",
  sgst: "SGST",
  igst: "IGST",
  grand_total: "Grand total",
};

export const FIELDS = Object.keys(FIELD_NAMES) as (keyof Extraction)[];

export function seconds(milliseconds: number): string {
  return `${(milliseconds / 1000).toFixed(1)} s`;
}

export function dollars(usd: number): string {
  return usd === 0 ? "$0" : `$${usd.toFixed(4)}`;
}

export function pct(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined) return "n/a";
  return `${(value * 100).toFixed(digits)}%`;
}

export function costPerThousand(score: ModelScore): number {
  return score.invoices_scored ? (score.cost_usd / score.invoices_scored) * 1000 : 0;
}
