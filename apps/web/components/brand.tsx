import Link from "next/link";

import { cn } from "@/lib/utils";

/** The name as the logo writes it: lowercase, in the display serif, with a full stop. */
const WORDMARK = "careerpilot.";

/**
 * The logo, the same everywhere: the wordmark and nothing else. `compact`: the short form
 * ("c.") on a black tile, for a collapsed sidebar or a phone bar. The name stays readable to
 * screen readers either way.
 */
export function Logo({
  className,
  href = "/",
  compact = false,
}: {
  className?: string;
  href?: string;
  compact?: boolean;
}) {
  return (
    <Link
      href={href}
      aria-label="CareerPilot"
      className={cn("inline-flex items-center rounded-lg", className)}
    >
      {compact ? (
        <span
          aria-hidden
          className="grid size-9 place-items-center rounded-[0.65rem] bg-primary pb-0.5 font-heading text-[1.35rem] leading-none tracking-[-0.03em] text-primary-foreground"
        >
          c.
        </span>
      ) : (
        <span aria-hidden className="font-heading text-[1.75rem] leading-none tracking-[-0.03em]">
          {WORDMARK}
        </span>
      )}
    </Link>
  );
}
