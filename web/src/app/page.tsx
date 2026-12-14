import { HeadlineStats } from "@/components/HeadlineStats";
import { ReportCard } from "@/components/ReportCard";
import { RouterPanel } from "@/components/RouterPanel";
import { ThemeToggle } from "@/components/ThemeToggle";
import { TryIt } from "@/components/TryIt";
import { Section } from "@/components/ui";

const REPO_URL = "https://github.com/Avaya02/understudy";

const STEPS = [
  { name: "Generate", text: "Synthetic GST invoices in 12 layouts, each with an answer key." },
  { name: "Teach", text: "Qwen3.5-9B extracts every invoice. Each call is saved as a trace." },
  { name: "Check", text: "Label-free rules accept or reject each answer. The key is never used." },
  { name: "Train", text: "LoRA fine-tune of Qwen3.5-2B on the answers that passed." },
  { name: "Evaluate", text: "Every model scored on 3 layouts held out of training." },
  { name: "Route", text: "Shadow, canary, full. Checker fails fall back to the big model." },
];

const NAV = [
  { href: "#try", label: "Try it" },
  { href: "#report", label: "Report card" },
  { href: "#router", label: "Router" },
];

export default function Home() {
  return (
    <div className="flex min-h-full flex-col">
      <header className="sticky top-0 z-10 border-b border-line bg-bg/80 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-5">
          <a href="#" className="flex items-center gap-2 font-semibold tracking-tight text-ink">
            <span className="grid size-6 place-items-center rounded-md bg-accent font-mono text-xs text-white">u</span>
            understudy
          </a>
          <nav className="flex items-center gap-1 text-sm">
            {NAV.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="hidden rounded-md px-3 py-1.5 text-muted transition-colors hover:text-ink sm:block"
              >
                {item.label}
              </a>
            ))}
            <a
              href={REPO_URL}
              className="rounded-md px-3 py-1.5 text-muted transition-colors hover:text-ink"
              target="_blank"
              rel="noreferrer"
            >
              GitHub
            </a>
            <ThemeToggle />
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-5">
        <section className="pt-16 pb-14 sm:pt-24">
          <p className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-xs text-muted">
            <span className="size-1.5 rounded-full bg-accent" />
            Open-source kit · Apache-2.0
          </p>
          <h1 className="mt-6 max-w-3xl text-4xl font-semibold leading-[1.08] tracking-tight text-ink sm:text-5xl">
            Train a small model to take over one job from a big one, and prove it is good enough.
          </h1>
          <p className="mt-5 max-w-2xl text-lg leading-relaxed text-muted">
            Understudy distils one narrow task, reading Indian GST invoices into JSON, into a 2B model that runs on a
            laptop. It measures the result on layouts the model never saw, and routes traffic to it only where a
            label-free checker can vouch for the answer.
          </p>
          <div className="mt-10">
            <HeadlineStats />
          </div>
        </section>

        <section aria-label="How it works" className="pb-16">
          <ol className="grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-2 lg:grid-cols-6">
            {STEPS.map((step, index) => (
              <li key={step.name} className="bg-surface px-4 py-4">
                <p className="font-mono text-[11px] text-faint">0{index + 1}</p>
                <p className="mt-1 text-sm font-medium text-ink">{step.name}</p>
                <p className="mt-1 text-xs leading-relaxed text-muted">{step.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <Section
          id="try"
          eyebrow="Try it"
          title="Run the trained student on an invoice"
          description="Samples come from the held-out layouts, taken in file order rather than hand-picked. The base model's and the big model's answers beside them are saved from the evaluation run."
        >
          <TryIt />
        </Section>

        <Section
          id="report"
          eyebrow="Report card"
          title="How every model did on unseen layouts"
          description="The only source of numbers on this page, the README and anything else. Losses are shown as plainly as wins."
        >
          <ReportCard />
        </Section>

        <Section
          id="router"
          eyebrow="Router"
          title="Switching traffic over safely"
          description="Before the student takes real traffic, the router runs it in the big model's shadow and records how often they agree."
        >
          <RouterPanel />
        </Section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-5 py-8 text-xs leading-relaxed text-muted sm:flex-row sm:justify-between">
          <p className="max-w-xl">
            Every invoice here is synthetic: generated by code, with made-up businesses and random GSTINs that only
            follow the format rules. Any match with a real business is chance. Do not paste real invoices.
          </p>
          <p className="sm:text-right">
            Inspired by Agnost AI (YC S26).
            <br />
            Apache-2.0 ·{" "}
            <a href={REPO_URL} className="underline underline-offset-2 hover:text-ink" target="_blank" rel="noreferrer">
              Source on GitHub
            </a>
          </p>
        </div>
      </footer>
    </div>
  );
}
