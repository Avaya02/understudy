import { pct } from "@/lib/api";
import { modelName, shortDate, type ConsoleData } from "@/lib/console";
import { Command, Empty, Facts, Section, Status } from "./parts";
import { VersionChart } from "./VersionChart";

export function Overview({ data }: { data: ConsoleData }) {
  const { replay } = data;
  const isOff = data.alerts.filter((alert) => alert.student === data.student).at(-1)?.kind === "tripped";
  return (
    <>
      <Section title="Who answers">
        <Facts
          rows={[
            ["Answers first", <strong key="s" className="font-medium">{modelName(isOff ? data.big_model : data.student)}</strong>],
            [
              isOff ? "On hold" : "Backup",
              isOff
                ? `${modelName(data.student)} waits until a person turns it back on`
                : `${modelName(data.big_model)}, whenever the checker rejects an answer`,
            ],
            ["Safety switch", <SafetySwitch key="w" data={data} isOff={isOff} />],
          ]}
        />
      </Section>

      <Section
        title="Every retrain, on the same two exams"
        note="The share of invoices with all 11 fields right. A new student replaces the current one only if it scores higher on every test."
      >
        <VersionChart data={data} />
      </Section>

      <Section
        title="Side by side with the big model"
        note="In shadow mode the big model still answers. The student answers the same invoices beside it, so nothing is at risk."
      >
        {replay ? (
          <Facts
            rows={[
              ["Invoices replayed", replay.requests.toLocaleString("en-IN")],
              ["Passed the checker", pct(1 - replay.fallback_rate)],
              ["Every field matched", `${pct(replay.agreement_rate)} of answers were the same as ${modelName(data.big_model)}'s`],
              ["Requests that failed", String(replay.errors)],
            ]}
          />
        ) : (
          <Empty>
            No replay yet. Run <Command>understudy replay</Command>.
          </Empty>
        )}
      </Section>

      {replay && <Cost data={data} rejected={replay.fallback_rate} />}
    </>
  );
}

function SafetySwitch({ data, isOff }: { data: ConsoleData; isOff: boolean }) {
  const trips = data.alerts.filter((alert) => alert.kind === "tripped");
  const lastTrip = trips.at(-1);
  return (
    <>
      <Status tone={isOff ? "bad" : "good"}>{isOff ? "Student turned off" : "Watching"}</Status>
      <p className="mt-1 text-text/60">
        {lastTrip
          ? `Last tripped ${shortDate(lastTrip.created_at)}: ${modelName(lastTrip.student)} passed only ${pct(lastTrip.pass_rate, 0)} of its last ${lastTrip.answers} checks, and ${pct(lastTrip.minimum, 0)} is the least allowed.`
          : "It has never tripped. If too few recent answers pass the checker, the big model takes over by itself."}
      </p>
    </>
  );
}

function Cost({ data, rejected }: { data: ConsoleData; rejected: number }) {
  const big = data.models.find((model) => model.name === data.big_model);
  if (!big) return null;
  const withStudent = big.cost_per_thousand * rejected;
  return (
    <Section
      title="Model bill for 1,000 invoices"
      note="Worked out from the replay: the big model is paid only for the answers the checker rejects. Your own server for the student is extra."
    >
      <Facts
        rows={[
          [`${modelName(data.big_model)} alone`, `$${big.cost_per_thousand.toFixed(2)}`],
          [`${modelName(data.student)} with backup`, `$${withStudent.toFixed(2)}`],
        ]}
      />
    </Section>
  );
}
