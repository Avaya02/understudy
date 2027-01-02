import Link from "next/link";
import { GitHubIcon } from "@/components/Icons";
import { Logo } from "@/components/Logo";
import { REPO_URL, WRAP } from "./parts";

const LINK = "px-1 py-2.5 whitespace-nowrap text-text/75 transition-colors hover:text-text";

export function HomeHeader({ hasApp }: { hasApp: boolean }) {
  return (
    <header className={`${WRAP} flex h-20 items-center justify-between`}>
      <Link href="/">
        <Logo className="h-[26px] sm:h-8" />
      </Link>
      <nav aria-label="Main" className="flex items-center gap-3 text-[14px] sm:gap-7 sm:text-[16px]">
        <Link href="/results" className={`${LINK} hidden sm:block`}>
          Results
        </Link>
        {/* A site built without the app has nothing to log in to. */}
        {hasApp && (
          <Link href="/login" className={`${LINK} max-[359px]:hidden`}>
            Log in
          </Link>
        )}
        <a href={REPO_URL} target="_blank" rel="noreferrer" aria-label="GitHub" className={`${LINK} hidden sm:block`}>
          <GitHubIcon className="size-[22px]" />
        </a>
        <Link
          href={hasApp ? "/signup" : "#start"}
          className="bg-text px-4 py-2 font-medium sm:py-[9px] whitespace-nowrap text-bg transition-opacity hover:opacity-85 sm:px-5"
        >
          Get started
        </Link>
      </nav>
    </header>
  );
}
