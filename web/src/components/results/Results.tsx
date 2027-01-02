import { pct } from "@/lib/format";
import { examplesText, trainingRun as run } from "@/lib/training";
import { Fade } from "../home/Fade";
import { HomeHeader } from "../home/HomeHeader";
import { Heading, WRAP } from "../home/parts";
import { LearningCurve } from "./LearningCurve";
import { Facts, PANEL, Section } from "./parts";
import { ScoreChart } from "./ScoreChart";

const { student, big } = run.models;
const [low, high] = run.gap_to_big_model.map((gap) => Math.abs(gap * 100).toFixed(1));

const MAKING: [string, string][] = [
  ["Real data in", `${examplesText(run.real_answers)} AI answers. Some mention several brands, which made ${examplesText(run.examples_labelled)} examples`],
  ["Labelled by", `An open-licence teacher, DeepSeek V4.1 Flash, for $${run.teacher_cost_usd.toFixed(2)}`],
  ["Passed the checks", `${examplesText(run.train_examples)} to train on, and ${run.validation_examples} kept aside to watch for memorising`],
  ["Training", `${run.training_minutes} minutes on one rented GPU`],
  ["GPU bill", `$${run.session_cost_usd.toFixed(2)} for the whole ${Math.round(run.session_minutes)}-minute session, with the exam taken before and after`],
  ["Exam", `${run.cases} cases from 3 questions kept out of training`],
];

const LIMITS = [
  `The 4B model is level with the big model, not better. The true gap could be anywhere from ${low} points behind to ${high} points ahead.`,
  "Claude wrote the exam’s answer key, following the product’s own rules. No person has checked all of it.",
  `The exam covers one brand and its competitors, and holds only ${run.criticism} criticisms against ${run.praise} pieces of praise.`,
  "The big model was scored on answers it had already given, using the product’s own prompt.",
  "We have not measured what the 4B model costs to run, so we make no claim that it is cheaper.",
];

/** The one job trained on real data: scores, learning, cost and limits. Every number is from training-run.json. */
export function Results({ hasApp }: { hasApp: boolean }) {
  return (
    <>
      <Opening hasApp={hasApp} />
      <div className="on-paper">
        <div className={`${WRAP} py-6 lg:py-8`}>
          <Section
            title={["Weighed on", "one exam"]}
            note="How much of the praise and how much of the criticism each model found and labelled correctly. The score is the average of the two."
          >
            <ScoreChart />
          </Section>
          <Section
            title={["Watching", "it learn"]}
            note="The 4B model’s error during training; lower is better. It also fell on examples kept aside, so it was learning the job and not just memorising."
          >
            <div className={PANEL}>
              <LearningCurve training={run.training_loss} validation={run.validation_loss} epochs={2} />
            </div>
          </Section>
          <Section title={["How it", "was made"]} note="The answers belong to a company, so only the numbers are shown here.">
            <Facts rows={MAKING} />
          </Section>
        </div>
      </div>
      <Fade colors={["paper", "haze", "dusk", "ground"]} />
      <div className="on-ground">
        <div className={`${WRAP} pt-6 pb-10 lg:pb-14`}>
          <Section title={["What it does", "not prove"]} note="Read these before you trust the numbers above.">
            <ul>
              {LIMITS.map((limit) => (
                <li key={limit} className="border-t border-text/20 py-5 text-[16px] leading-6 text-pretty last:border-b">
                  {limit}
                </li>
              ))}
            </ul>
          </Section>
        </div>
      </div>
    </>
  );
}

function Opening({ hasApp }: { hasApp: boolean }) {
  return (
    <section className="on-ground">
      <div className="sky">
        <HomeHeader hasApp={hasApp} />
        <div className={`${WRAP} grid gap-x-6 gap-y-12 pt-12 pb-20 lg:grid-cols-2 lg:items-end`}>
          <div>
            <Heading as="h1" lines={["One real job"]} className="heading-shadow text-[clamp(56px,17vw,103px)]" />
            <p className="mt-5 max-w-[32rem] text-[17px] leading-7 text-pretty text-text/85">
              A real product uses a big model to find the praise and the criticism in what AI assistants say about a
              brand. We trained a small open model to do the same job.
            </p>
          </div>
          <div className="lg:justify-self-end">
            <p className="flex items-baseline gap-x-4 text-[42px] leading-none font-medium tracking-[-0.04em] tabular-nums min-[390px]:text-[52px] sm:text-[80px] lg:max-xl:text-[68px]">
              <span className="text-text/75">{pct(student.before!.score)}</span>
              <span aria-label="to" className="relative -top-[0.12em] text-[0.6em] text-text/75">
                →
              </span>
              <span className="text-small">{pct(student.after.score)}</span>
            </p>
            <p className="mt-5 max-w-[32rem] text-[17px] leading-7 text-pretty text-text/85">
              Our 4B model, before and after training, on questions it never saw. The big model in use today scores{" "}
              {pct(big.after.score)}.
            </p>
          </div>
        </div>
      </div>
      <Fade colors={["soft", "dusk", "haze", "paper"]} />
    </section>
  );
}
