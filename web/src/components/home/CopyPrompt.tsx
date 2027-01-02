"use client";

import { useEffect, useState } from "react";

const BUTTON_TEXT = { ready: "Copy", copied: "Copied", refused: "Select it below" };

/** A name for the prompt with a copy button. The whole text shows when copying is refused. */
export function CopyPrompt({ prompt }: { prompt: string }) {
  const [status, setStatus] = useState<keyof typeof BUTTON_TEXT>("ready");

  useEffect(() => {
    if (status !== "copied") return;
    const timer = setTimeout(() => setStatus("ready"), 2500);
    return () => clearTimeout(timer);
  }, [status]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(prompt);
      setStatus("copied");
    } catch {
      // Some browsers refuse clipboard access, so the whole text opens to be copied by hand.
      setStatus("refused");
    }
  }

  return (
    <div className="bg-panel text-[14px] max-[359px]:text-[12px] sm:text-[16px]">
      <div className="flex h-11 items-stretch justify-between">
        <p className="truncate pl-4 leading-11 sm:pl-5">
          Setup prompt for your coding agent
        </p>
        <button
          type="button"
          onClick={copy}
          aria-label={status === "ready" ? "Copy the setup prompt" : undefined}
          className="shrink-0 cursor-pointer bg-text px-4 leading-11 font-medium text-bg transition-opacity hover:opacity-85 sm:px-5"
        >
          <span aria-live="polite">{BUTTON_TEXT[status]}</span>
        </button>
      </div>
      {status === "refused" && (
        <pre
          tabIndex={0}
          aria-label="The whole setup prompt"
          className="h-80 overflow-y-auto border-t border-text/15 p-5 font-mono text-[13px] leading-6 break-words whitespace-pre-wrap text-text/80"
        >
          {prompt}
        </pre>
      )}
    </div>
  );
}
