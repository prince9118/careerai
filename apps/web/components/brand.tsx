import Link from "next/link";
import { CompassIcon } from "lucide-react";

import { cn } from "@/lib/utils";

export function Logo({ className, href = "/" }: { className?: string; href?: string }) {
  return (
    <Link href={href} className={cn("flex items-center gap-2 font-semibold tracking-tight", className)}>
      <span className="flex size-7 items-center justify-center rounded-lg bg-primary text-primary-foreground">
        <CompassIcon className="size-4" aria-hidden />
      </span>
      CareerPilot
    </Link>
  );
}
