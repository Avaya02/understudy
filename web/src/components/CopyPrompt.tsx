"use client";

import { useEffect, useState } from "react";
import { PROMPT_FILE } from "@/lib/setupPrompt";

const LOOKS = {
  solid: "bg-white text-black hover:opacity-85 transition-opacity",
  outline: "border border-white/30 text-white hover:border-white/60 transition-colors",
};

export function CopyPrompt({ prompt, look }: { prompt: string; look: keyof typeof LOOKS }) {
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2500);
    return () => clearTimeout(timer);
  }, [copied]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(prompt);
      setCopied(true);
    } catch {
      // Some browsers refuse clipboard access, so open the prompt to be copied by hand.
      window.location.assign(PROMPT_FILE);
    }
  }

  return (
    <button
      type="button"
      onClick={copy}
      className={`min-w-[13rem] cursor-pointer rounded-full px-7 py-3.5 text-[16px] font-medium ${LOOKS[look]}`}
    >
      <span aria-live="polite">{copied ? "Copied" : "Copy setup prompt"}</span>
    </button>
  );
}
