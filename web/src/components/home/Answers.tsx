"use client";

import { useState } from "react";
import { ANSWER_SCENES, type AnswerName, answerScene, SETTLED } from "./answerScene";
import { PixelArt } from "./PixelArt";
import { useFrames } from "./useFrames";

const ANSWERS: { name: AnswerName; title: string; text: string; label: string }[] = [
  {
    name: "switch",
    title: "Switch now",
    text: "A cheaper model you can use today keeps up with your big one.",
    label: "A small robot and a big robot balance a pair of scales. The sign shows a tick.",
  },
  {
    name: "train",
    title: "Train one",
    text: "Nothing ready-made keeps up, but your bill is big enough to train a small model of your own.",
    label: "A small robot lifts a barbell on a pair of scales. The big robot is still heavier.",
  },
  {
    name: "stay",
    title: "Stay",
    text: "The big model is worth its price on this job, and we say so.",
    label: "A big robot easily outweighs a small one. The sign shows a cross.",
  },
];

/** The three answers as tabs. The scale swings to the one that is chosen. */
export function Answers() {
  const [box, frame] = useFrames(SETTLED);
  const [choice, setChoice] = useState({ index: 0, since: 0, from: 0 });
  const { name, text, label } = ANSWERS[choice.index];

  function choose(index: number) {
    // The count never moves for people who ask for less motion, so the scale is settled at once.
    const since = frame === SETTLED ? 0 : frame;
    if (index !== choice.index) setChoice({ index, since, from: ANSWER_SCENES[name].tilt });
  }

  return (
    <div ref={box}>
      <div role="group" aria-label="The three answers" className="grid grid-cols-3">
        {ANSWERS.map((answer, index) => (
          <button
            key={answer.name}
            type="button"
            aria-pressed={index === choice.index}
            onClick={() => choose(index)}
            className="h-14 cursor-pointer border-t border-text/20 text-[14px] max-[359px]:text-[13px] font-medium text-figure transition-colors hover:bg-figure/10 aria-pressed:border-figure aria-pressed:bg-figure aria-pressed:text-light sm:text-[18px]"
          >
            {answer.title}
          </button>
        ))}
      </div>
      <div className="on-ground flex flex-col justify-between gap-x-10 gap-y-8 px-6 pt-10 sm:flex-row sm:px-10">
        <p aria-live="polite" className="max-w-[20rem] text-[20px] leading-8 text-pretty max-sm:min-h-32 sm:pb-10 lg:text-[22px]">
          {text}
        </p>
        <div className="shrink-0 self-center sm:self-end [--u:2px] xl:[--u:3px]">
          <PixelArt picture={answerScene(name, frame - choice.since, choice.from)} label={label} />
        </div>
      </div>
    </div>
  );
}
