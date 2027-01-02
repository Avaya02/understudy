import type { Metadata } from "next";
import { Fade } from "@/components/home/Fade";
import { HomeFooter } from "@/components/home/HomeFooter";
import { Results } from "@/components/results/Results";

export const metadata: Metadata = {
  title: "Results | Swapdown",
  description: "A small model trained on a real product's job: its scores before and after, how it learned, and what the test can't prove.",
};

export default function ResultsPage() {
  const hasApp = Boolean(process.env.SWAPDOWN_APP_API_URL);
  return (
    <div className="deep-page [--u:2px] min-[360px]:[--u:2.5px] min-[460px]:[--u:3px]">
      <main>
        <Results hasApp={hasApp} />
      </main>
      <Fade colors={["ground", "deep"]} />
      <HomeFooter hasApp={hasApp} />
    </div>
  );
}
