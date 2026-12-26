import { pct } from "@/lib/api";
import { modelName, shortDate, type ConsoleData } from "@/lib/console";
import { Command, Empty, Facts, Section, Status } from "./parts";
import { VersionChart } from "./VersionChart";

export function Overview({ data }: { data: ConsoleData }) {
  const { replay } = data;
  const isOff = data.alerts.filter((alert) => alert.student === data.student).at(-1)?.kind === "tripped";
  return (
    <>
      {isOff ? <OnHold data={data} /> : <Answering data={data} />}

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

function lastTrip(data: ConsoleData) {
  return data.alerts.filter((alert) => alert.kind === "tripped").at(-1);
}

function OnHold({ data }: { data: ConsoleData }) {
  const trip = lastTrip(data);
  const student = modelName(data.student);
  return (
    <Section title={`${student} is on hold, and ${modelName(data.big_model)} answers for now`} note={data.alert_note}>
      <Facts
        rows={[
          [
            "What happened",
            trip &&
              `On ${shortDate(trip.created_at)}, only ${pct(trip.pass_rate, 0)} of its last ${trip.answers} answers passed the checker. The least allowed is ${pct(trip.minimum, 0)}, so the safety switch turned it off.`,
          ],
          [
            "What happens next",
            <>
              Only a person can turn it back on, with <Command>understudy serve --clear-alert</Command>.
            </>,
          ],
        ]}
      />
    </Section>
  );
}

function Answering({ data }: { data: ConsoleData }) {
  const trip = lastTrip(data);
  return (
    <Section title={`${modelName(data.student)} answers first`}>
      <Facts
        rows={[
          ["Backup", `${modelName(data.big_model)}, whenever the checker rejects an answer`],
          [
            "Safety switch",
            <>
              <Status tone="good">Watching</Status>
              <p className="mt-1 text-text/60">
                {trip
                  ? `It last tripped on ${shortDate(trip.created_at)}, when ${modelName(trip.student)} passed only ${pct(trip.pass_rate, 0)} of ${trip.answers} checks. A person has turned the student back on since.`
                  : "It has never tripped. If too few recent answers pass the checker, the big model takes over by itself."}
              </p>
            </>,
          ],
        ]}
      />
    </Section>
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
