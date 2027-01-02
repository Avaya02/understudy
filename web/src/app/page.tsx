import { readFileSync } from "node:fs";
import { join } from "node:path";
import Link from "next/link";
import { setupPrompt } from "@/components/app/sendExamples";
import { Fade } from "@/components/home/Fade";
import { Hero } from "@/components/home/Hero";
import { HomeFooter } from "@/components/home/HomeFooter";
import { HowItWorks } from "@/components/home/HowItWorks";
import { UNDERLINED } from "@/components/home/parts";
import { RealResult } from "@/components/home/RealResult";
import { Start } from "@/components/home/Start";
import { PROMPT_FILE, RECEIVE_URL } from "@/lib/setupPrompt";

// Read once, when the site is built. The file has a line break every 100 characters, so those lines are joined.
const KIT_PROMPT = readFileSync(join(process.cwd(), "public", PROMPT_FILE), "utf8")
  .replace(/(?<=^- .{70,})\n {2}(?=\S)/gm, " ")
  .replace(/(?<=^.{80,})\n(?=[^\s-])/gm, " ");

const KEEP_NOTE = "Paste it into Claude Code, Codex or Cursor. It needs no account.";
const SEND_NOTE = (
  <>
    It needs a{" "}
    <Link href="/signup" className={UNDERLINED}>
      free key
    </Link>
    . We delete your calls after 30 days.
    <br />
    Or{" "}
    <a href={PROMPT_FILE} className={UNDERLINED}>
      keep them on your machine
    </a>
    .
  </>
);

export default function Home() {
  // A site built without the app has nowhere to send calls to.
  const hasApp = Boolean(process.env.SWAPDOWN_APP_API_URL);
  const prompt = hasApp ? setupPrompt(RECEIVE_URL) : KIT_PROMPT;
  return (
    <div className="deep-page [--u:2px] min-[360px]:[--u:2.5px] min-[460px]:[--u:3px]">
      <main>
        <Hero prompt={prompt} hasApp={hasApp} />
        <HowItWorks />
        <Fade colors={["paper", "haze", "dusk", "ground"]} />
        <RealResult />
        <Start prompt={prompt} note={hasApp ? SEND_NOTE : KEEP_NOTE} />
      </main>
      <HomeFooter hasApp={hasApp} />
    </div>
  );
}
