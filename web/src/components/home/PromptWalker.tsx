"use client";

import { PixelArt } from "./PixelArt";
import { LETTER, SMALL_MODEL, SMALL_STEP } from "./sprites";
import { useFrames } from "./useFrames";

const WALK = 110; // frames from one end to the other
const PACE = 4; // frames for each step

/** A small robot that carries a letter along the top of the prompt, and stops above the copy button. */
export function PromptWalker() {
  const [box, frame] = useFrames(WALK, 0);
  const share = Math.min(frame / WALK, 1);
  const isStepping = share < 1 && Math.floor(frame / PACE) % 2 === 1;
  const robot = [...LETTER.map((row) => `.${row}.`), ...(isStepping ? SMALL_STEP : SMALL_MODEL)];
  return (
    <div ref={box} aria-hidden className="[--u:2.5px]">
      <PixelArt
        picture={robot.map((row) => [...row])}
        label=""
        className="relative"
        style={{ left: `calc(1.25rem + ${share} * (100% - 4.85rem))` }}
      />
    </div>
  );
}
