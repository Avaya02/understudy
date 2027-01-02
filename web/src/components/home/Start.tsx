import type { ReactNode } from "react";
import { CopyPrompt } from "./CopyPrompt";
import { Heading, WRAP } from "./parts";
import { PromptWalker } from "./PromptWalker";

/** The end of the page, in the ground under the stairs: the prompt once more, as wide as the heading. `note` says what it needs. */
export function Start({ prompt, note }: { prompt: string; note: ReactNode }) {
  return (
    <section id="start" className="on-ground bg-deep [--panel:var(--color-ground)]">
      <div className={`${WRAP} flex flex-col items-center pt-16 pb-16 lg:pt-20 lg:pb-20`}>
        <div>
          <Heading lines={["Start with one prompt"]} className="text-[min(86px,(100vw-2.5rem)/8.45)] whitespace-nowrap" />
          <div className="mt-8">
            <PromptWalker />
            <CopyPrompt prompt={prompt} />
          </div>
        </div>
        <p className="mt-5 text-center text-[15px] leading-7 text-balance text-text/85">{note}</p>
      </div>
    </section>
  );
}
