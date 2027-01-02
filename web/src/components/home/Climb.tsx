"use client";

import type { CSSProperties } from "react";
import { pct } from "@/lib/format";
import { trainingRun } from "@/lib/training";
import { CLIMB, CLIMBED, climbScene } from "./climbScene";
import { PixelArt } from "./PixelArt";
import { useFrames } from "./useFrames";

const { student, big } = trainingRun.models;
const PAGE_EDGE = CLIMB.big + 14; // the column that meets the right edge of the page's text on wide screens
const SIZE = {
  "--u": `min(3px, 100vw / ${CLIMB.width})`,
  "--wide": `calc(${CLIMB.width} * var(--u))`,
  "--edge": `calc(${PAGE_EDGE} * var(--u))`,
} as CSSProperties;
const UPSTAIRS = CLIMB.height - CLIMB.top;

/** The stairs, from one edge of the page to the other. Their ground goes on below as the next section. */
export function Climb() {
  const [box, frame] = useFrames(CLIMBED, 0);
  return (
    <div
      style={SIZE}
      className="relative [--left:calc(50%-var(--wide)/2)] lg:[--left:calc(50%+min(36rem,50%-2rem)-var(--edge))]"
    >
      <div aria-hidden>
        <PixelArt picture={climbScene(frame)} label="" className="relative" style={{ left: "var(--left)" }} />
        {/* The upper floor goes on to the right edge, unless the picture already fills the screen. */}
        <div
          className="absolute right-0 bottom-0 border-t-[length:var(--u)] border-line bg-deep max-[732px]:hidden"
          style={{ left: across(CLIMB.width - 1), top: down(UPSTAIRS) }}
        />
        {/* The lower floor comes from the left edge. It starts where the ground below does, 1px up. */}
        <div
          className="absolute left-0 -mt-px h-(--u) bg-line"
          style={{ width: across(CLIMB.stairs), top: down(CLIMB.height) }}
        />
      </div>
      {/* The climb starts when the numbers on the lower floor come into view. */}
      <div ref={box} className="-mt-px h-20 bg-deep sm:h-24">
        <Score
          score={student.before!.score}
          name="Before training"
          at={CLIMB.start}
          floor={CLIMB.height}
          className="max-md:left-5! md:-translate-x-1/2 md:text-center"
        />
        <Score
          score={student.after.score}
          name="After training"
          at={CLIMB.small}
          floor={UPSTAIRS}
          className={`-translate-x-1/2 text-center transition-opacity duration-300 ${frame < CLIMBED ? "opacity-0" : ""}`}
        />
        <Score
          score={big.after.score}
          name="Big model"
          at={CLIMB.big}
          floor={UPSTAIRS}
          className="-translate-x-1/2 text-center"
        />
      </div>
    </div>
  );
}

const across = (column: number) => `calc(var(--left) + ${column} * var(--u))`;
const down = (row: number) => `calc(${row} * var(--u))`;

type ScoreProps = { score: number; name: string; at: number; floor: number; className: string };

/** A score in the ground, under the robot that it belongs to. */
function Score({ score, name, at, floor, className }: ScoreProps) {
  return (
    <p className={`absolute whitespace-nowrap ${className}`} style={{ left: across(at), top: down(floor + 6) }}>
      <span className="block text-[20px] leading-7 font-medium tracking-[-0.03em] tabular-nums sm:text-[28px] sm:leading-9">
        {pct(score)}
      </span>
      <span className="block text-[12px] leading-5 text-text/80 sm:text-[14px]">{name}</span>
    </p>
  );
}
