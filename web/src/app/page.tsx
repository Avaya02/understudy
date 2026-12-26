import Link from "next/link";
import type { ReactNode } from "react";
import { HeroBackdrop } from "@/components/HeroBackdrop";
import { CheckIcon, FallbackIcon, StudentIcon } from "@/components/Icons";
import { Results } from "@/components/Results";
import { ScanResult } from "@/components/ScanResult";
import { REPO_URL, SiteHeader } from "@/components/SiteHeader";
import { TryIt } from "@/components/TryIt";

const FEATURES: { icon: ReactNode; title: string; text: string }[] = [
  {
    icon: <StudentIcon />,
    title: "Learns one job",
    text: "A 9B teacher answers thousands of examples. Only answers that pass the checker become training data for a 2B student.",
  },
  {
    icon: <CheckIcon />,
    title: "Checked on every call",
    text: "Rules test what can be tested without an answer key: GSTIN check digits, the tax arithmetic, and that every value is on the page.",
  },
  {
    icon: <FallbackIcon />,
    title: "The big model as a safety net",
    text: "When the checker rejects the student's answer, the router asks the big model instead. The caller never sees the difference.",
  },
];

const LOOP = [
  { title: "Find", text: "Rejected answers are grouped by what went wrong. Half of each group is locked away as a test." },
  { title: "Retrain", text: "The teacher answers the other half, and a new student trains on what passes the checker." },
  { title: "Gate", text: "The new student must beat the old one on every test ever made, or it is turned away." },
  { title: "Propose", text: "A pull request shows the scores. Merging it is what puts the new student in charge." },
];

export default function Home() {
  return (
    <div className="flex min-h-full flex-col">
      <SiteHeader />

      <main className="flex-1">
        <section className="relative mx-2 flex min-h-[calc(100svh-5.5rem)] items-center justify-center overflow-hidden rounded-[28px] px-6 py-24 sm:mx-3">
          <HeroBackdrop />
          <div className="relative mx-auto max-w-3xl text-center">
            <h1 className="text-[44px] leading-[1.02] font-medium tracking-[-0.035em] text-balance text-white sm:text-[76px]">
              Small models that take over one job
            </h1>
            <p className="mx-auto mt-7 max-w-xl text-[17px] leading-7 text-pretty text-white/75 sm:text-[19px]">
              Understudy trains a 2B model to do one narrow task your big model does today, and checks every answer
              before it ships.
            </p>
            <a
              href="#try"
              className="mt-10 inline-block rounded-full bg-white px-7 py-3.5 text-[16px] font-medium text-black transition-opacity hover:opacity-85"
            >
              Try it live
            </a>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-5 pt-28 sm:px-8">
          <div className="grid border-y border-white/10 md:grid-cols-3 md:divide-x md:divide-white/10">
            {FEATURES.map((feature) => (
              <div key={feature.title} className="border-b border-white/10 px-1 py-10 last:border-b-0 md:border-b-0 md:px-10">
                <span className="text-text/85">{feature.icon}</span>
                <h2 className="mt-7 text-[21px] font-medium tracking-tight">{feature.title}</h2>
                <p className="mt-3 text-[16px] leading-7 text-text/55">{feature.text}</p>
              </div>
            ))}
          </div>
        </section>

        <section id="try" className="mx-auto max-w-6xl scroll-mt-6 px-5 pt-32 sm:px-8">
          <h2 className="text-[34px] leading-tight font-medium tracking-[-0.025em] sm:text-[44px]">
            Watch it read an invoice
          </h2>
          <p className="mt-4 max-w-xl text-[17px] leading-7 text-text/55">
            The first job: turning the text of an Indian GST invoice into JSON. Every invoice here is synthetic.
          </p>
          <div className="mt-10">
            <TryIt />
          </div>
        </section>

        <section id="results" className="mx-auto max-w-6xl scroll-mt-6 px-5 pt-32 sm:px-8">
          <h2 className="text-[34px] leading-tight font-medium tracking-[-0.025em] text-balance sm:text-[44px]">
            How it scores against the big model
          </h2>
          <Results />
        </section>

        <section className="mx-auto max-w-6xl px-5 pt-32 sm:px-8">
          <div className="grid gap-12 md:grid-cols-2 md:gap-16">
            <div>
              <h2 className="text-[34px] leading-tight font-medium tracking-[-0.025em] text-balance sm:text-[44px]">
                Find the step worth replacing
              </h2>
              <p className="mt-4 max-w-md text-[17px] leading-7 text-pretty text-text/60">
                An agent calls the big model for many small jobs. A scan of its calls shows what each one costs, and
                whether rules could catch a small model&apos;s mistakes there.
              </p>
            </div>
            <ScanResult />
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-5 pt-32 sm:px-8">
          <div className="grid gap-12 md:grid-cols-2 md:gap-16">
            <div>
              <h2 className="text-[34px] leading-tight font-medium tracking-[-0.025em] text-balance sm:text-[44px]">
                Every mistake becomes a test
              </h2>
              <p className="mt-4 max-w-md text-[17px] leading-7 text-pretty text-text/55">
                One command turns the answers the checker rejected into a better model. A person still makes the final
                call.
              </p>
              <Link
                href="/console"
                className="mt-8 inline-block rounded-full border border-white/15 px-6 py-3 text-[15px] font-medium transition-colors hover:border-white/35"
              >
                Open the console
              </Link>
            </div>
            <ol className="divide-y divide-white/10 border-y border-white/10">
              {LOOP.map((step) => (
                <li key={step.title} className="py-5">
                  <h3 className="text-[17px] font-medium">{step.title}</h3>
                  <p className="mt-1.5 text-[16px] leading-7 text-pretty text-text/55">{step.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>
      </main>

      <footer className="mt-32 overflow-hidden">
        <p
          aria-hidden
          className="-mb-[0.22em] text-center text-[19vw] leading-none font-semibold tracking-[-0.06em] text-white/[0.05] select-none"
        >
          Understudy
        </p>
        <div className="border-t border-white/10">
          <div className="mx-auto flex max-w-6xl flex-col gap-2 px-5 py-8 text-[14px] text-text/45 sm:flex-row sm:justify-between sm:px-8">
            <p>Open source, Apache-2.0.</p>
            <a href={REPO_URL} target="_blank" rel="noreferrer" className="hover:text-text">
              Source on GitHub
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
