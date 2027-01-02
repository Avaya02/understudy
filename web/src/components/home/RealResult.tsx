import Link from "next/link";
import { trainingRun } from "@/lib/training";
import { Climb } from "./Climb";
import { Heading, UNDERLINED, WRAP } from "./parts";

/** The one job measured so far, with the same three numbers as /results. On wide screens both sides start and end together. */
export function RealResult() {
  return (
    <section className="on-ground">
      <div className={`${WRAP} grid gap-x-6 gap-y-12 pt-16 pb-20 lg:grid-cols-3 lg:pt-20`}>
        <div className="flex flex-col justify-between gap-y-4 text-[15px] leading-6 text-pretty text-text/85">
          <div>
            <Heading lines={["One job from", "a real app"]} />
            <p className="mt-5 max-w-[22rem]">
              It finds the praise and the criticism in what AI assistants say about a brand. The ready-made model kept up
              without any training, so our answer was: switch now.
            </p>
          </div>
          <p className="max-w-[22rem]">
            Scored on {trainingRun.cases} questions. The three are too close to rank.{" "}
            <Link href="/results" className={`${UNDERLINED} whitespace-nowrap`}>
              How it was tested
            </Link>
          </p>
        </div>
        <div className="lg:col-span-2">
          <Climb />
        </div>
      </div>
    </section>
  );
}
