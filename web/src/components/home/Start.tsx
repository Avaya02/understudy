import type { CSSProperties, ReactNode } from "react";
import { CopyPrompt } from "./CopyPrompt";
import { lettering } from "./lettering";
import { WRAP } from "./parts";
import { PixelArt } from "./PixelArt";
import { LETTER, SMALL_MODEL } from "./sprites";

const TITLE = "Start with one prompt";
const TITLE_PICTURE = lettering([TITLE]);
const ROBOT = [...LETTER.map((row) => `.${row}.`), ...SMALL_MODEL].map((row) => [...row]);

/** The end of the page: the prompt once more, exactly as wide as the heading. `note` says what it needs. */
export function Start({ prompt, note }: { prompt: string; note: ReactNode }) {
  const width = TITLE_PICTURE[0].length;
  return (
    <section id="start" className="on-ground">
      <div
        className={`${WRAP} flex flex-col items-center pt-12 pb-24 lg:pt-16 lg:pb-32`}
        style={{ "--u": `min(2.5px, (100vw - 2.5rem) / ${width})` } as CSSProperties}
      >
        <h2>
          <span className="sr-only">{TITLE}</span>
          <span aria-hidden>
            <PixelArt picture={TITLE_PICTURE} label="" />
          </span>
        </h2>
        <div className="mt-8" style={{ width: `calc(${width} * var(--u))` }}>
          <div aria-hidden className="ml-5 [--u:2.5px]">
            <PixelArt picture={ROBOT} label="" />
          </div>
          <CopyPrompt prompt={prompt} />
        </div>
        <p className="mt-5 text-center text-[15px] leading-7 text-balance text-text/85">{note}</p>
      </div>
    </section>
  );
}
