import Link from "next/link";
import { CompassIcon } from "lucide-react";

import { cn } from "@/lib/utils";

export function Logo({ className, href = "/" }: { className?: string; href?: string }) {
  return (
    <Link
      href={href}
      className={cn(
        "group/logo flex items-center gap-2 font-heading text-[1.05rem] font-bold tracking-tight",
        className,
      )}
    >
      <span className="flex size-8 items-center justify-center rounded-xl bg-brand text-brand-foreground shadow-[2px_2px_0_0_var(--foreground)] transition-transform duration-500 ease-out group-hover/logo:rotate-[18deg]">
        <CompassIcon className="size-4" aria-hidden />
      </span>
      CareerPilot
    </Link>
  );
}
