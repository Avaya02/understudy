import type { ReactNode } from "react";

export function Section({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="mt-14 first:mt-0">
      <h2 className="text-[21px] font-medium tracking-tight">{title}</h2>
      {note && <p className="mt-2 max-w-2xl text-[15px] leading-6 text-pretty text-text/60">{note}</p>}
      <div className="mt-6">{children}</div>
    </section>
  );
}

export type Tone = "good" | "bad" | "quiet";

const DOTS: Record<Tone, string> = { good: "bg-emerald-400", bad: "bg-amber-400", quiet: "bg-white/30" };

// The colour only repeats what the words already say.
export function Status({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      <span className={`size-2 shrink-0 rounded-full ${DOTS[tone]}`} />
      {children}
    </span>
  );
}

export function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="divide-y divide-white/10 border-y border-white/10">
      {rows.map(([name, value]) => (
        <div key={name} className="grid gap-1 py-3.5 text-[15px] sm:grid-cols-[13rem_1fr] sm:gap-6">
          <dt className="text-text/60">{name}</dt>
          <dd className="leading-6 tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-2xl border border-white/10 px-6 py-10 text-[15px] leading-6 text-text/60">{children}</p>
  );
}

export function Command({ children }: { children: string }) {
  return <code className="font-mono text-[13px] text-text/85">{children}</code>;
}
