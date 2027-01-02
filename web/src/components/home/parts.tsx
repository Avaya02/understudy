/** The width and side space that every part of the home page shares. */
export const WRAP = "mx-auto w-full max-w-[76rem] px-5 sm:px-8";

export const REPO_URL = "https://github.com/Avaya02/swapdown";

export const UNDERLINED = "underline decoration-1 underline-offset-4 transition-opacity hover:opacity-70";

type HeadingProps = { lines: string[]; as?: "h1" | "h2"; className?: string };

/** A heading in pixel letters, one line of text per entry. */
export function Heading({ lines, as: Tag = "h2", className = "text-[52px] max-[359px]:text-[44px] xl:text-[68px]" }: HeadingProps) {
  return (
    <Tag className={`heading ${className}`}>
      {lines.map((line) => (
        <span key={line} className="block">
          {line}{" "}
        </span>
      ))}
    </Tag>
  );
}
