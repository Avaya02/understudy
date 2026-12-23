import Link from "next/link";
import { GitHubIcon, LogoIcon } from "./Icons";

export const REPO_URL = "https://github.com/Avaya02/understudy";

export function SiteHeader() {
  return (
    <header className="flex h-20 items-center justify-between px-5 sm:px-8">
      <Link href="/" className="flex items-center gap-3 text-text">
        <LogoIcon />
        <span className="text-[19px] font-medium tracking-tight">Understudy</span>
      </Link>
      <nav className="flex items-center gap-3">
        <Link
          href="/console"
          className="rounded-full px-3 py-2.5 text-[15px] text-text/70 transition-colors hover:text-text sm:px-4"
        >
          Console
        </Link>
        <a
          href={REPO_URL}
          target="_blank"
          rel="noreferrer"
          aria-label="Understudy on GitHub"
          className="grid size-10 place-items-center rounded-full border border-white/10 text-text/80 transition-colors hover:border-white/25 hover:text-text"
        >
          <GitHubIcon />
        </a>
        <a
          href={REPO_URL}
          target="_blank"
          rel="noreferrer"
          className="hidden rounded-full bg-text px-5 py-2.5 text-[15px] font-medium text-bg transition-opacity hover:opacity-85 sm:block"
        >
          Get started
        </a>
      </nav>
    </header>
  );
}
