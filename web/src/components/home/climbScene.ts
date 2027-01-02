// The columns of the real result. One row of pixels is one percent, and a robot stands on top.
import { blank, box, type Picture, stand } from "./pixels";
import { BARBELL, BIG_MODEL, DONE_LETTER, SMALL_MODEL } from "./sprites";

const WIDTH = 68;
export const CLIMB_HEIGHT = 110; // the big model's head touches the top
const CENTRE = WIDTH / 2;
const WAIT = 14; // frames before the first lift
const REP = 10; // frames for one lift
const REPS = 7;

/** The number of frames until the small model has reached its score. */
export const CLIMBED = WAIT + REPS * REP;

export function bigColumn(score: number): Picture {
  const { picture, top } = column(score, "b");
  stand(picture, BIG_MODEL, CENTRE, top);
  return picture;
}

export function readyColumn(score: number): Picture {
  const { picture, top } = column(score, "a");
  stand(picture, SMALL_MODEL, CENTRE, top);
  stand(picture, DONE_LETTER, CENTRE, top - SMALL_MODEL.length);
  return picture;
}

/** The small model starts at `before`. Every lift of the barbell takes it higher, and the yellow is what it gained. */
export function trainedColumn(before: number, after: number, age: number): Picture {
  const lifting = Math.min(Math.max(age - WAIT, 0), REPS * REP);
  const half = REP / 2;
  const lifts = Math.floor(lifting / REP) + Math.max(0, (lifting % REP) - half) / half;
  const gained = Math.round(((after - before) * 100 * lifts) / REPS);

  const { picture, top } = column(before, "a", gained);
  const isDown = age > WAIT && age < CLIMBED && lifting % REP < half;
  const robot = isDown ? SMALL_MODEL.slice(0, -2) : SMALL_MODEL;
  stand(picture, robot, CENTRE, top);
  stand(picture, BARBELL, CENTRE, top - robot.length);
  return picture;
}

/** A block as tall as the score with a coloured edge, and `gained` more rows of that colour on top of it. */
function column(score: number, ink: string, gained = 0): { picture: Picture; top: number } {
  const picture = blank(WIDTH, CLIMB_HEIGHT);
  const rows = Math.round(score * 100);
  const top = CLIMB_HEIGHT - rows - gained;
  box(picture, 0, CLIMB_HEIGHT - rows, WIDTH, rows, "d");
  box(picture, 0, top, WIDTH, Math.max(gained, 2), ink);
  return { picture, top };
}
