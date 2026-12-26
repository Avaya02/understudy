import { Fragment } from "react";
import { pct } from "@/lib/api";
import { wrongValues, type WrongValue } from "@/lib/compare";
import { fieldName, modelName, problems, shareRight, studentVersion, type ConsoleData, type Problem } from "@/lib/console";
import { Command, Empty } from "./parts";

const ROWS_SHOWN = 4;

export function Failures({ data }: { data: ConsoleData }) {
  if (data.failures.length === 0) {
    return (
      <Empty>
        No failure groups yet. Run <Command>understudy mine</Command> after checking a model&apos;s answers.
      </Empty>
    );
  }
  // Newest student first: its failures are the ones still being worked on.
  const list = problems(data).sort((a, b) => (studentVersion(b.model) ?? 0) - (studentVersion(a.model) ?? 0));
  return (
    <>
      <p className="max-w-2xl text-[15px] leading-6 text-pretty text-text/60">
        Answers the checker rejected, grouped by what went wrong. Each group became a test that every later student must
        pass, and the test invoices are never used for training. A model wrote the names and descriptions.
      </p>
      <div className="mt-10 space-y-16">
        {list.map((problem) => (
          <ProblemCard key={problem.key} data={data} problem={problem} />
        ))}
      </div>
    </>
  );
}

function ProblemCard({ data, problem }: { data: ConsoleData; problem: Problem }) {
  const students = data.models
    .filter((model) => studentVersion(model.name) && shareRight(model, problem.sets) !== null)
    .sort((a, b) => studentVersion(a.name)! - studentVersion(b.name)!);
  const wrong = firstMistakes(problem);
  return (
    <article>
      <h2 className="text-[21px] font-medium tracking-tight text-balance">{problem.name}</h2>
      <p className="mt-2 max-w-2xl text-[15px] leading-6 text-pretty text-text/60">
        {modelName(problem.model)} got {problem.answers} answers rejected on one invoice style ({problem.layout}), and{" "}
        {problem.tests} of them are now a test.{" "}
        {problem.description}
      </p>
      <p className="mt-5 text-[15px] leading-7 tabular-nums">
        Fully right on this test:{" "}
        {students.map((model, index) => (
          <Fragment key={model.name}>
            {index > 0 && ", "}
            <span className="whitespace-nowrap">
              <span className="text-text/60">{modelName(model.name)}</span> {pct(shareRight(model, problem.sets), 0)}
            </span>
          </Fragment>
        ))}
      </p>
      <table className="mt-5 w-full table-fixed text-left text-[14px] leading-5">
        <thead className="text-text/60">
          <tr className="border-b border-white/10">
            <th className="w-[34%] py-3 pr-4 font-normal">What was wrong</th>
            <th className="w-[36%] py-3 pr-4 font-normal">The model said</th>
            <th className="py-3 font-normal">Right answer</th>
          </tr>
        </thead>
        <tbody>
          {wrong.map((value, index) => (
            <tr key={index} className="border-b border-white/10 align-top">
              <td className="py-3 pr-4">{value.place}</td>
              <td className="py-3 pr-4 font-mono text-[13px] break-all text-amber-300">{value.said}</td>
              <td className="py-3 font-mono text-[13px] break-all">{value.right}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </article>
  );
}

// The first wrong value of each rejected field, a few across the examples.
function firstMistakes(problem: Problem): WrongValue[] {
  const mistakes = problem.examples.flatMap((example) =>
    example.fields.flatMap((field) => wrongValues(fieldName(field.field), field.value, field.expected).slice(0, 1)),
  );
  return mistakes.slice(0, ROWS_SHOWN);
}
