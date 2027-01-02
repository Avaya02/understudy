// The stairs of the real result. The small model climbs them to where the big one stands.
import { blank, box, type Picture, stand } from "./pixels";
import { BARBELL, BIG_MODEL, DONE_LETTER, SMALL_MODEL } from "./sprites";

const STEPS = 6;
const STEP = { left: 30, width: 18, height: 9 };
const WAIT = 14; // frames before the first jump
const JUMP = 12; // frames for one jump, with the squat before it
const SQUAT = 4;
const LEAP = 8; // how far above a straight line it jumps

/** Where everything stands, in pixels. `top` is how high the last floor is above the first one. */
export const CLIMB = { width: 244, height: 86, top: (STEPS + 1) * STEP.height, start: 15, stairs: STEP.left, small: 154, big: 216 };

/** The number of frames until the small model has arrived. */
export const CLIMBED = WAIT + (STEPS + 1) * JUMP;

/** Where the small model rests: the first floor, the middle of every step, and the last floor. */
const RESTS = [CLIMB.start, ...Array.from({ length: STEPS }, (_, step) => STEP.left + (step + 0.5) * STEP.width), CLIMB.small];

export function climbScene(age: number): Picture {
  const picture = blank(CLIMB.width, CLIMB.height);
  const jumping = Math.min(Math.max(age - WAIT, 0), CLIMBED - WAIT);
  const jumps = Math.floor(jumping / JUMP);
  drawStairs(picture, jumps);
  stand(picture, BIG_MODEL, CLIMB.big, CLIMB.height - CLIMB.top);

  const isDown = age > WAIT && jumps <= STEPS && jumping % JUMP < SQUAT;
  const robot = isDown ? SMALL_MODEL.slice(0, -2) : SMALL_MODEL;
  const { x, feet } = positionAt(jumps, jumping % JUMP);
  stand(picture, robot, x, feet);
  stand(picture, jumps > STEPS ? DONE_LETTER : BARBELL, x, feet - robot.length);
  return picture;
}

/** The steps it has reached turn yellow. */
function drawStairs(picture: Picture, reached: number) {
  for (let step = 1; step <= STEPS; step++) {
    const [left, top] = [STEP.left + (step - 1) * STEP.width, CLIMB.height - step * STEP.height];
    box(picture, left, top, STEP.width, step * STEP.height, "d");
    box(picture, left, top, STEP.width, step <= reached ? 2 : 1, step <= reached ? "a" : "l");
  }
  const end = STEP.left + STEPS * STEP.width;
  box(picture, end, CLIMB.height - CLIMB.top, CLIMB.width - end, CLIMB.top, "d");
  box(picture, end, CLIMB.height - CLIMB.top, CLIMB.width - end, 1, "l");
}

/** Where its feet are, `frame` frames into the jump that follows `jumps` others. */
function positionAt(jumps: number, frame: number) {
  const share = Math.max(0, frame - SQUAT + 1) / (JUMP - SQUAT + 1);
  const from = RESTS[jumps];
  const to = RESTS[jumps + 1] ?? from;
  const height = (jumps + share) * STEP.height + 4 * share * (1 - share) * LEAP;
  return { x: Math.round(from + (to - from) * share), feet: CLIMB.height - Math.round(height) };
}
