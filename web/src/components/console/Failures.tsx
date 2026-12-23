import { Fragment } from "react";
import { pct } from "@/lib/api";
import { fieldName, modelName, studentVersion, valueText, type ConsoleData, type FailureGroup } from "@/lib/console";
import { Command, Empty } from "./parts";

export function Failures({ data }: { data: ConsoleData }) {
  if (data.failures.length === 0) {
    return (
      <Empty>
        No failure groups yet. Run <Command>understudy mine</Command> after checking a model&apos;s answers.
      </Empty>
    );
  }
  // Newest student first: its failures are the ones still being worked on.
  const groups = [...data.failures].sort((a, b) => (studentVersion(b.model) ?? 0) - (studentVersion(a.model) ?? 0));
  return (
    <>
      <p className="max-w-2xl text-[15px] leading-6 text-pretty text-text/60">
        Answers the checker rejected, grouped by what went wrong. Each group became a test that every later student must
        pass, and none of those invoices is ever used for training. A model wrote the group names.
      </p>
      <div className="mt-10 space-y-16">
        {groups.map((group) => (
          <Group key={group.set_name} data={data} group={group} />
        ))}
      </div>
    </>
  );
}

function Group({ data, group }: { data: ConsoleData; group: FailureGroup }) {
  const { cluster } = group;
  const students = data.models
    .filter((model) => studentVersion(model.name) && model.scores[group.set_name])
    .sort((a, b) => studentVersion(a.name)! - studentVersion(b.name)!);
  return (
    <article>
      <h2 className="text-[21px] font-medium tracking-tight text-balance">{cluster.name}</h2>
      <p className="mt-2 max-w-2xl text-[15px] leading-6 text-pretty text-text/60">
        {cluster.answers} answers from {modelName(group.model)} were rejected; {cluster.invoice_ids.length} are now a
        test. {cluster.description}
      </p>
      <p className="mt-5 text-[15px] leading-7 tabular-nums">
        Fully right on this test:{" "}
        {students.map((model, index) => (
          <Fragment key={model.name}>
            {index > 0 && ", "}
            <span className="whitespace-nowrap">
              <span className="text-text/60">{modelName(model.name)}</span>{" "}
              {pct(model.scores[group.set_name].fully_right, 0)}
            </span>
          </Fragment>
        ))}
      </p>
      <div className="mt-5 overflow-x-auto">
        <table className="w-full min-w-[44rem] table-fixed text-left text-[14px]">
          <thead className="text-text/60">
            <tr className="border-b border-white/10">
              <th className="w-[17%] py-3 pr-4 font-normal">Field</th>
              <th className="w-[29%] py-3 pr-4 font-normal">The model said</th>
              <th className="w-[24%] py-3 pr-4 font-normal">Right answer</th>
              <th className="py-3 font-normal">Why it was rejected</th>
            </tr>
          </thead>
          <tbody>
            {group.examples.map((example) =>
              example.fields.slice(0, 2).map((field) => (
                <tr key={`${example.invoice_id}-${field.field}`} className="border-b border-white/10 align-top">
                  <td className="py-3 pr-4">{fieldName(field.field)}</td>
                  <td className="py-3 pr-4 font-mono text-[12.5px] leading-5 break-all">
                    <span className="line-clamp-4">{valueText(field.value)}</span>
                  </td>
                  <td className="py-3 pr-4 font-mono text-[12.5px] leading-5 break-all text-text/75">
                    <span className="line-clamp-4">{valueText(field.expected)}</span>
                  </td>
                  <td className="py-3 leading-5 text-text/70">
                    <span className="line-clamp-4">{field.reason}</span>
                  </td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
    </article>
  );
}
