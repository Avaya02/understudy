import Link from "next/link";
import { trainingRun } from "@/lib/training";
import { Climb } from "./Climb";
import { Heading, UNDERLINED, WRAP } from "./parts";

/** The one job measured so far, with the same three numbers as /results. */
export function RealResult() {
  return (
    <section className="on-ground">
      <div className={`${WRAP} grid gap-x-6 gap-y-12 py-20 lg:grid-cols-3 lg:py-28`}>
        <div>
          <Heading lines={["One job from", "a real app"]} />
          <p className="mt-5 max-w-[22rem] text-[15px] leading-6 text-pretty text-text/85">
            It finds the praise and the criticism in what AI assistants say about a brand. The ready-made model kept up
            without any training, so our answer was: switch now.
          </p>
        </div>
        <div className="lg:col-span-2">
          <Climb />
          <p className="mt-8 max-w-[40rem] text-[15px] leading-6 text-pretty text-text/85">
            Praise and criticism found and labelled correctly, on {trainingRun.cases} questions. The three scores are too
            close to rank, and we have not measured what the small one costs to run.{" "}
            <Link href="/results" className={`${UNDERLINED} whitespace-nowrap`}>
              How it was tested
            </Link>
          </p>
        </div>
      </div>
    </section>
  );
}
