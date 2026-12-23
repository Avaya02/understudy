import type { Metadata } from "next";
import { Console } from "@/components/console/Console";
import { SiteHeader } from "@/components/SiteHeader";

export const metadata: Metadata = {
  title: "Console | Understudy",
  description: "Every agent run, failure group, retrain and gate decision Understudy has recorded. Read-only.",
};

export default function ConsolePage() {
  return (
    <div className="flex min-h-full flex-col">
      <SiteHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-5 pt-6 pb-28 sm:px-8">
        <Console />
      </main>
    </div>
  );
}
