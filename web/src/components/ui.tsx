import type { ReactNode } from "react";

export function Section({
  id,
  eyebrow,
  title,
  description,
  children,
}: {
  id: string;
  eyebrow: string;
  title: string;
  description?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section id={id} className="scroll-mt-20 border-t border-line py-16 sm:py-20">
      <p className="font-mono text-xs uppercase tracking-[0.14em] text-accent">{eyebrow}</p>
      <h2 className="mt-3 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">{title}</h2>
      {description && <p className="mt-3 max-w-2xl text-[15px] leading-relaxed text-muted">{description}</p>}
      <div className="mt-10">{children}</div>
    </section>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-xl border border-line bg-surface ${className}`}>{children}</div>;
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`animate-pulse rounded-md bg-surface-2 ${className}`} />;
}

export function EmptyState({ title, hint }: { title: string; hint: ReactNode }) {
  return (
    <Card className="px-6 py-10 text-center">
      <p className="font-medium text-ink">{title}</p>
      <p className="mt-2 text-sm text-muted">{hint}</p>
    </Card>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <Card className="border-bad/40 px-6 py-6">
      <p className="text-sm font-medium text-bad">Could not load this part of the page.</p>
      <p className="mt-1 text-sm text-muted">{message}</p>
    </Card>
  );
}

export function Mark({ ok, label }: { ok: boolean | null; label: string }) {
  if (ok === null) {
    return <span className="text-faint" aria-label={`${label}: unknown`}>—</span>;
  }
  return (
    <span
      className={`inline-flex size-5 items-center justify-center rounded-full text-[11px] font-bold ${
        ok ? "bg-good/15 text-good" : "bg-bad/15 text-bad"
      }`}
      aria-label={`${label}: ${ok ? "yes" : "no"}`}
    >
      {ok ? "✓" : "✕"}
    </span>
  );
}

export function Code({ children }: { children: ReactNode }) {
  return <code className="rounded bg-surface-2 px-1.5 py-0.5 font-mono text-[0.85em] text-ink">{children}</code>;
}
