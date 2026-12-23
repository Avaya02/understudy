"use client";

import { useSyncExternalStore } from "react";
import { shortDate, type ConsoleData } from "@/lib/console";
import { useApi } from "@/lib/useApi";
import { Failures } from "./Failures";
import { Models } from "./Models";
import { Overview } from "./Overview";
import { Command, Empty } from "./parts";
import { Traces } from "./Traces";

const TABS = [
  { id: "overview", name: "Overview", view: Overview },
  { id: "traces", name: "Traces", view: Traces },
  { id: "failures", name: "Failures", view: Failures },
  { id: "models", name: "Models", view: Models },
];

// The open tab lives in the URL (/console#failures), so a link can point straight at it.
function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

function useOpenTab() {
  const hash = useSyncExternalStore(
    subscribe,
    () => window.location.hash.slice(1),
    () => "",
  );
  return TABS.find((tab) => tab.id === hash) ?? TABS[0];
}

export function Console() {
  const state = useApi<ConsoleData>("/api/console");
  const open = useOpenTab();
  const View = open.view;
  return (
    <>
      <h1 className="text-[34px] leading-tight font-medium tracking-[-0.025em] sm:text-[40px]">Console</h1>
      <p className="mt-3 max-w-2xl text-[16px] leading-7 text-pretty text-text/60">
        What the loop has done: the agent runs it read, the failures it found, and each model it trained. Read-only, and
        every invoice is synthetic.
        {state.status === "ready" && ` Saved ${shortDate(state.data.created_at)}.`}
      </p>
      <nav aria-label="Console" className="mt-8 flex gap-6 overflow-x-auto border-b border-white/10 sm:gap-8">
        {TABS.map((tab) => (
          <a
            key={tab.id}
            href={`#${tab.id}`}
            aria-current={tab === open ? "page" : undefined}
            className={`-mb-px border-b py-3 text-[16px] transition-colors ${
              tab === open ? "border-text text-text" : "border-transparent text-text/55 hover:text-text"
            }`}
          >
            {tab.name}
          </a>
        ))}
      </nav>
      <div className="mt-10">
        {state.status === "loading" && <Loading />}
        {state.status === "error" && <Empty>{state.message}</Empty>}
        {state.status === "empty" && (
          <Empty>
            Nothing saved yet. Run <Command>understudy demo-export</Command> to fill this page.
          </Empty>
        )}
        {state.status === "ready" && <View data={state.data} />}
      </div>
    </>
  );
}

function Loading() {
  return (
    <div role="status" aria-label="Loading" className="space-y-4">
      {["w-2/5", "w-full", "w-full", "w-4/5"].map((width, index) => (
        <div key={index} className={`h-6 animate-pulse rounded-md bg-white/[0.06] motion-reduce:animate-none ${width}`} />
      ))}
    </div>
  );
}
