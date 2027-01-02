import type { CSSProperties } from "react";
import { CopyPrompt } from "./CopyPrompt";
import { Fade } from "./Fade";
import { HomeHeader } from "./HomeHeader";
import { Heading, WRAP } from "./parts";
import { WEIGHING } from "./weighingScene";
import { Caption, WeighingStage } from "./WeighingStage";

export function Hero({ prompt, hasApp }: { prompt: string; hasApp: boolean }) {
  return (
    <section className="on-ground">
      <div className="sky">
        <HomeHeader hasApp={hasApp} />
        <div className={`${WRAP} relative z-10 pt-12 pb-10`}>
          <Heading as="h1" lines={["Big model.", "Small job."]} className="heading-shadow text-[clamp(64px,9vw,129px)]" />
          <p className="mt-5 text-[17px] leading-7 text-pretty text-text/85 sm:text-[19px]">
            We test cheaper models on your app’s real LLM calls, and tell you when to switch.
          </p>
          <div className="mt-6 max-w-[30rem]">
            <CopyPrompt prompt={prompt} />
          </div>
        </div>
        <Scale />
      </div>
      <Fade colors={["deep", "ground", "dusk", "haze", "paper"]} />
    </section>
  );
}

/** On wide screens the scale rises beside the words, from the left edge of the page to the right one. */
function Scale() {
  const fromTheRight = WEIGHING.right - WEIGHING.post;
  return (
    <div style={{ "--from-right": fromTheRight } as CSSProperties}>
      <WeighingStage className="xl:-mt-16 xl:[--u:4px] [--at:57%] sm:[--at:50%] lg:[--at:calc(min(100%-2rem,50%+36rem)-var(--from-right)*var(--u))]">
        <Caption at={WEIGHING.left} className="max-lg:hidden">Cheaper models</Caption>
        <Caption at={WEIGHING.big} className="-translate-x-1/2">Today’s model</Caption>
        <Caption at={WEIGHING.app} className="-translate-x-1/2 max-lg:hidden">Your app</Caption>
      </WeighingStage>
    </div>
  );
}
