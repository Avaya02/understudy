import { pct } from "@/lib/api";
import { gateLines, modelName, shareRight, studentVersion, testColumns, type ConsoleData, type GateVerdict } from "@/lib/console";
import { Command, Empty, Section, Status } from "./parts";

export function Models({ data }: { data: ConsoleData }) {
  // Students first, newest on top, then everything they are compared with.
  const models = [...data.models].sort((a, b) => (studentVersion(b.name) ?? 0) - (studentVersion(a.name) ?? 0));
  const columns = testColumns(data);
  return (
    <>
      <Section
        title="Invoices fully right, on every test"
        note="All 11 fields must match the answer key. A student's mistakes become tests, so it starts at 0% on its own. A dash means the model has not taken that test."
      >
        <div className="overflow-x-auto">
          <table className="w-full min-w-[46rem] text-left text-[15px] tabular-nums">
            <thead className="align-bottom text-[14px] text-text/60">
              <tr className="border-b border-white/10">
                <th className="py-3 pr-4 font-normal">Model</th>
                {columns.map((column) => (
                  <th key={column.title} className="py-3 pl-5 text-right leading-5 font-normal">
                    {column.title}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {models.map((model) => (
                <tr key={model.name} className="border-b border-white/10">
                  <th scope="row" className="py-3 pr-4 font-normal whitespace-nowrap">
                    {model.is_live ? <Status tone="good">{modelName(model.name)}, current</Status> : modelName(model.name)}
                  </th>
                  {columns.map((column) => {
                    const share = shareRight(model, column.sets);
                    return (
                      <td key={column.title} className="py-3 pl-5 text-right">
                        {share === null ? <span className="text-text/50">–</span> : pct(share)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section
        title="Gate decisions"
        note="A new student must beat the current one on every test, and clear the go-live bar on today's exam and the first one."
      >
        {data.gates.length === 0 ? (
          <Empty>
            No student has been judged yet. Run <Command>understudy gate --candidate student-v2</Command>.
          </Empty>
        ) : (
          <div className="space-y-12">
            {[...data.gates].reverse().map((gate) => (
              <Gate key={gate.candidate} data={data} gate={gate} />
            ))}
          </div>
        )}
      </Section>
    </>
  );
}

function Gate({ data, gate }: { data: ConsoleData; gate: GateVerdict }) {
  const run = data.improve_runs.find((item) => item.candidate === gate.candidate);
  const failed = gate.go_live.checks.filter((check) => !check.passed);
  const lines = gateLines(data, gate);
  const worse = lines.filter((line) => !line.passed);
  return (
    <article>
      <h3 className="text-[17px] font-medium">
        <Status tone={gate.passed ? "good" : "bad"}>
          {modelName(gate.candidate)} {gate.passed ? "replaced" : "did not replace"} {modelName(gate.current)}
        </Status>
      </h3>
      <p className="mt-2 max-w-2xl text-[15px] leading-6 text-pretty text-text/60">
        {run &&
          `Trained by one command on ${run.train_examples.toLocaleString("en-IN")} examples, ${run.train_examples_from_traffic} of them from the agent's own invoices, for about $${run.gpu_cost_usd.toFixed(2)} of GPU time. `}
        {gate.passed
          ? "Better on every test, and over the bar."
          : [
              ...(worse.length > 0 ? [`Not better on ${worse.length} of ${lines.length} tests.`] : []),
              ...failed.map((check) => `${check.name}: ${pct(check.value, 2)}, and the minimum is ${pct(check.minimum, 0)}.`),
            ].join(" ")}
      </p>
      <div className="mt-4 overflow-x-auto">
        <table className="w-full min-w-[34rem] text-left text-[15px] tabular-nums">
          <thead className="text-[14px] text-text/60">
            <tr className="border-b border-white/10">
              <th className="py-2.5 pr-4 font-normal">Test</th>
              <th className="py-2.5 pl-4 text-right font-normal">Invoices</th>
              <th className="py-2.5 pl-4 text-right font-normal">{modelName(gate.current)}</th>
              <th className="py-2.5 pl-4 text-right font-normal">{modelName(gate.candidate)}</th>
              <th className="w-32 py-2.5 pl-8 font-normal">Result</th>
            </tr>
          </thead>
          <tbody>
            {lines.map((line) => (
              <tr key={line.set_name} className="border-b border-white/10">
                <td className="py-2.5 pr-4">{line.set_name}</td>
                <td className="py-2.5 pl-4 text-right">{line.invoices}</td>
                <td className="py-2.5 pl-4 text-right">{pct(line.current)}</td>
                <td className="py-2.5 pl-4 text-right">{pct(line.candidate)}</td>
                <td className="py-2.5 pl-8">
                  <Status tone={line.passed ? "good" : "bad"}>{line.passed ? "Better" : "Not better"}</Status>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </article>
  );
}
