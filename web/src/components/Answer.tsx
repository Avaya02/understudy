import { FIELDS, FIELD_NAMES, seconds, type Extraction, type FieldResult, type LineItem, type TryResult } from "@/lib/api";
import { wrongValues } from "@/lib/compare";

/** One row per field. While the model writes, rows fill in from the top. */
export function Fields({ answer, checks }: { answer: Partial<Extraction>; checks: FieldResult[] | null }) {
  const writing = checks === null ? FIELDS.find((field) => !(field in answer)) : undefined;
  return (
    <dl className="divide-y divide-white/[0.07]">
      {FIELDS.map((field) => {
        const check = checks?.find((result) => result.field === field);
        const isWrong = check && (!check.checker_passed || check.correct === false);
        const items = field === "line_items" ? answer.line_items : undefined;
        return (
          <div key={field} className="py-2 text-[14px] leading-6">
            <div className="flex items-start justify-between gap-6">
              <dt className="flex shrink-0 items-center gap-2.5 text-text/60">
                <span
                  className={`size-1.5 rounded-full ${isWrong ? "bg-amber-400" : check ? "bg-emerald-400" : "bg-white/15"}`}
                />
                {FIELD_NAMES[field]}
              </dt>
              <dd className="min-w-0 text-right break-words tabular-nums">
                {field in answer ? summary(answer, field) : field === writing && <Cursor />}
                {isWrong && <span className="sr-only"> (needs a second look)</span>}
              </dd>
            </div>
            {items && items.length > 0 && <Items items={items} />}
          </div>
        );
      })}
    </dl>
  );
}

function summary(answer: Partial<Extraction>, field: keyof Extraction): string {
  const value = answer[field];
  if (value === null) return "not on the invoice";
  if (Array.isArray(value)) return `${value.length} ${value.length === 1 ? "line" : "lines"}`;
  return String(value);
}

function Items({ items }: { items: Partial<LineItem>[] }) {
  return (
    <ul className="mt-1 space-y-1 pl-4 text-[13px] leading-5 text-text/70">
      {items.map((item, index) => (
        <li key={index} className="flex justify-between gap-6">
          <span className="min-w-0">{item.description}</span>
          <span className="shrink-0 tabular-nums">
            {item.quantity && item.unit_price && `${item.quantity} × ${item.unit_price}`}
            {item.taxable_value && ` = ${item.taxable_value}`}
          </span>
        </li>
      ))}
    </ul>
  );
}

function Cursor() {
  return <span className="inline-block h-4 w-2 translate-y-0.5 animate-pulse bg-[#7ca6f5] motion-reduce:animate-none" />;
}

/** What the router would do with this answer, and why. */
export function Verdict({ result }: { result: TryResult }) {
  const { student } = result;
  return (
    <div>
      <p className="flex items-center gap-2.5 text-[20px] font-medium tracking-tight">
        <span className={`size-2 rounded-full ${student.passed ? "bg-emerald-400" : "bg-amber-400"}`} />
        {heading(result)}
      </p>
      <p className="mt-2 text-[15px] leading-6 text-pretty text-text/65">
        {student.passed ? passedText(result) : rejectedText(result)}{" "}
        {student.cached ? "Shown from a saved run." : `It took ${seconds(student.latency_ms)}, live.`}
      </p>
    </div>
  );
}

// A pasted invoice is never sent to the big model, so the page must not say it was.
function heading(result: TryResult): string {
  if (result.student.passed) return "Answered by the 2B model";
  return result.answer ? "Handed to the big model" : "Rejected by the checker";
}

function wrongInKey(result: TryResult) {
  const { student, answer } = result;
  if (!answer || !student.extraction) return [];
  const said = student.extraction;
  return FIELDS.flatMap((field) => wrongValues(FIELD_NAMES[field], said[field], answer[field]));
}

function passedText(result: TryResult): string {
  const [missed] = wrongInKey(result);
  if (missed) {
    return `Every field passed the checker, but the answer key disagrees. ${missed.place} should be ${missed.right}, not ${missed.said}.`;
  }
  return result.answer
    ? "Every field passed the checker, and all 11 match the answer key."
    : "Every field passed the checker, so this answer would be served.";
}

function rejectedText(result: TryResult): string {
  const flagged = result.student.fields.filter((field) => !field.checker_passed);
  const names = flagged.map((field) => FIELD_NAMES[field.field]).join(", ");
  const caught = result.student.extraction
    ? `The checker stopped it at ${names} (${flagged[0]?.reason}).`
    : "The model did not return a readable answer.";
  const [wrong] = wrongInKey(result);
  const backup = result.comparisons.find((answer) => answer.model === "gemini" && answer.passed);
  if (wrong && backup) {
    return `${caught} ${wrong.place}: the model wrote ${wrong.said}, and the right value is ${wrong.right}. The big model got it right, so its answer is served instead.`;
  }
  return `${caught} In a real setup, the router would now ask the big model. This page never does.`;
}
