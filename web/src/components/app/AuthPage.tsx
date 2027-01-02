import { cookies } from "next/headers";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import { pct } from "@/lib/format";
import { trainingRun } from "@/lib/training";
import { Heading, UNDERLINED } from "../home/parts";
import { WEIGHING } from "../home/weighingScene";
import { Caption, WeighingStage } from "../home/WeighingStage";
import { Logo } from "../Logo";
import { SkipLogin } from "./SkipLogin";

type AuthPageProps = { title: string; children: ReactNode; other: { text: string; name: string; href: string } };

/** The frame of the login and sign-up pages: the form on paper, and beside it the landing page's scale. */
export function AuthPage({ title, children, other }: AuthPageProps) {
  if (!process.env.SWAPDOWN_APP_API_URL) notFound();
  return (
    <div className="paper-page grid min-h-dvh flex-1 lg:grid-cols-[5fr_7fr]">
      <main className="on-paper flex flex-col px-5 scheme-light sm:px-8">
        <Link href="/" className="flex h-20 items-center self-start">
          <Logo className="h-[26px] sm:h-8" />
        </Link>
        <div className="mx-auto flex w-full max-w-[25rem] flex-1 flex-col pt-6 pb-20 sm:justify-center">
          <Heading as="h1" lines={[title]} />
          <p className="mt-3 mb-8 text-[16px] text-text/80">
            {other.text}{" "}
            <Link href={other.href} className={`text-text ${UNDERLINED}`}>
              {other.name}
            </Link>
          </p>
          {children}
          <Suspense>
            <ReturningVisitor />
          </Suspense>
        </div>
      </main>
      <RealResult />
    </div>
  );
}

function RealResult() {
  const { student, big } = trainingRun.models;
  return (
    <aside className="on-ground hidden min-w-0 lg:block">
      {/* It stays in place when the form is taller than the window. */}
      <div className="sky sticky top-0 flex h-dvh min-h-[39rem] flex-col justify-between">
        <div className="px-10 pt-[18vh] xl:px-16">
          <h2 className="text-[23px] leading-[1.35] font-medium tracking-[-0.015em] text-pretty xl:text-[28px]">
            On one real job, a small model scored {pct(student.after.score)}.
            <br />
            The big one scored {pct(big.after.score)}.
          </h2>
          <p className="mt-4 text-[16px] leading-6 text-text/85">
            After training, on {trainingRun.cases} questions it had never seen.{" "}
            <Link href="/results" className={`text-text ${UNDERLINED}`}>
              See the result
            </Link>
          </p>
        </div>
        <WeighingStage className="mt-10 [--at:46%] [--u:3px] xl:[--u:4px]">
          <Caption at={WEIGHING.small} className="-translate-x-1/2">Cheaper model</Caption>
          <Caption at={WEIGHING.big} className="-translate-x-1/2">Today’s model</Caption>
          <Caption at={WEIGHING.app} className="-translate-x-1/2">Your app</Caption>
        </WeighingStage>
      </div>
    </aside>
  );
}

async function ReturningVisitor() {
  const hasCookie = (await cookies()).has("swapdown_session");
  return hasCookie ? <SkipLogin /> : null;
}
