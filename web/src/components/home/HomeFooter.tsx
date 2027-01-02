import Link from "next/link";
import { Logo } from "@/components/Logo";
import { lettering } from "./lettering";
import { REPO_URL, WRAP } from "./parts";
import { PixelArt } from "./PixelArt";

type Column = { title: string; links: { name: string; href: string }[] };

const PRODUCT: Column = {
  title: "Product",
  links: [
    { name: "How it works", href: "/#how" },
    { name: "Results", href: "/results" },
    { name: "Setup prompt", href: "/#start" },
  ],
};
const ACCOUNT: Column = {
  title: "Account",
  links: [
    { name: "Sign up", href: "/signup" },
    { name: "Log in", href: "/login" },
  ],
};
const OPEN_SOURCE: Column = {
  title: "Open source",
  links: [
    { name: "GitHub", href: REPO_URL },
    { name: "License", href: `${REPO_URL}/blob/main/LICENSE` },
    { name: "Report a problem", href: `${REPO_URL}/issues` },
  ],
};

export function HomeFooter({ hasApp }: { hasApp: boolean }) {
  // A site built without the app has no accounts.
  const columns = hasApp ? [PRODUCT, ACCOUNT, OPEN_SOURCE] : [PRODUCT, OPEN_SOURCE];
  return (
    <footer className="on-ground">
      <div className="bg-deep">
        <div className={`${WRAP} flex flex-col gap-x-6 gap-y-14 pt-16 pb-20 lg:flex-row lg:justify-between`}>
          <div>
            <Link href="/" className="inline-block">
              <Logo className="h-7" />
            </Link>
            <p className="mt-6 [--u:1px]">
              <span className="sr-only">Big model. Small job.</span>
              <span aria-hidden>
                <PixelArt picture={lettering(["Big model. Small job."])} label="" />
              </span>
            </p>
          </div>
          <nav aria-label="Footer" className="grid grid-cols-2 gap-x-6 gap-y-10 sm:grid-cols-3 lg:gap-x-20">
            {columns.map((column) => (
              <LinkColumn key={column.title} {...column} />
            ))}
          </nav>
        </div>
        <div className={WRAP}>
          <p className="flex flex-wrap justify-between gap-x-6 gap-y-1 border-t border-text/15 py-7 text-[14px] text-text/75">
            <span>© 2027 Swapdown</span>
            <span>Apache-2.0</span>
          </p>
        </div>
      </div>
    </footer>
  );
}

function LinkColumn({ title, links }: Column) {
  return (
    <div>
      <h2 className="text-[14px] text-text/75">{title}</h2>
      <ul className="mt-3">
        {links.map(({ name, href }) => (
          <li key={name}>
            <Link href={href} className="inline-block py-2 text-[16px] whitespace-nowrap transition-opacity hover:opacity-70">
              {name}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
