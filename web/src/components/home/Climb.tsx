"use client";

import type { ReactNode } from "react";
import { pct } from "@/lib/format";
import { trainingRun } from "@/lib/training";
import { bigColumn, CLIMB_HEIGHT, CLIMBED, readyColumn, trainedColumn } from "./climbScene";
import { PixelArt } from "./PixelArt";
import type { Picture } from "./pixels";
import { useFrames } from "./useFrames";

const { student, big, teacher } = trainingRun.models;
const before = student.before!.score;
const DASHES = "repeating-linear-gradient(90deg, var(--color-line) 0 calc(3 * var(--u)), transparent 0 calc(6 * var(--u)))";

/** Three models on columns as tall as their scores. The one we trained climbs to the line of the big one. */
export function Climb() {
  const [box, frame] = useFrames(CLIMBED, 0);
  const hasClimbed = frame >= CLIMBED;
  return (
    <div className="relative [--u:1.5px] max-[359px]:[--u:1.25px] sm:[--u:2.5px] xl:[--u:3px]">
      <div aria-hidden className="absolute inset-x-0 h-(--u)" style={{ top: fromTop(big.after.score), background: DASHES }} />
      <ul className="relative grid grid-cols-[auto_auto_auto] justify-between">
        <Column picture={bigColumn(big.after.score)} name="Today’s model" detail="The big one">
          <Score score={big.after.score} />
        </Column>
        <Column picture={readyColumn(teacher.after.score)} name="Ready-made" detail="DeepSeek V4.1 Flash">
          <Score score={teacher.after.score} />
        </Column>
        <Column picture={trainedColumn(before, student.after.score, frame)} name="Trained by us" detail="A small 4B model">
          <Score score={student.after.score} className={`text-ink transition-opacity duration-300 ${hasClimbed ? "" : "opacity-0"}`} />
          <p className="absolute inset-x-1 text-[12px] leading-4 text-balance sm:text-[14px]" style={{ top: fromTop(before, 5) }}>
            {pct(before)} before training
          </p>
        </Column>
      </ul>
      {/* The climb starts when this line, the floor of the picture, comes into view. */}
      <div ref={box} aria-hidden className="absolute inset-x-0 h-(--u) bg-line" style={{ top: `calc(${CLIMB_HEIGHT} * var(--u))` }} />
    </div>
  );
}

/** How far down the picture a score is, plus a few more rows. */
function fromTop(score: number, rows = 0) {
  return `calc(${CLIMB_HEIGHT - Math.round(score * 100) + rows} * var(--u))`;
}

type ColumnProps = { picture: Picture; name: string; detail: string; children: ReactNode };

/** One model on its column, with its score on the front and its name under the floor. */
function Column({ picture, name, detail, children }: ColumnProps) {
  return (
    <li className="relative w-min text-center">
      <div aria-hidden>
        <PixelArt picture={picture} label="" />
      </div>
      <p className="-mx-2 mt-4 text-[13px] leading-5 font-medium whitespace-nowrap min-[390px]:text-[14px] sm:text-[16px]">{name}</p>
      <p className="mt-0.5 text-[12px] leading-4 text-balance text-text/80 sm:text-[14px] sm:leading-5">{detail}</p>
      {children}
    </li>
  );
}

function Score({ score, className = "" }: { score: number; className?: string }) {
  return (
    <p
      className={`absolute inset-x-0 text-[20px] leading-none font-medium tracking-[-0.03em] tabular-nums sm:text-[28px] xl:text-[34px] ${className}`}
      style={{ top: fromTop(score, 9) }}
    >
      {pct(score)}
    </p>
  );
}
