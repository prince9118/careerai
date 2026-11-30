import Link from "next/link";
import { ArrowRightIcon, CheckIcon } from "lucide-react";

import { cn } from "@/lib/utils";

/** A titled region of a dashboard: one hairline frame, rows inside, an optional "see all". */
export function Panel({
  title,
  action,
  children,
  className,
}: {
  title: string;
  action?: { href: string; label: string };
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("min-w-0 rounded-3xl bg-card ring-1 ring-border", className)} aria-label={title}>
      <header className="flex items-center justify-between gap-3 px-5 pt-4 pb-3">
        <h2 className="text-lg tracking-tight">{title}</h2>
        {action && (
          <Link
            href={action.href}
            className="group inline-flex items-center gap-1 text-sm text-muted-foreground transition-colors hover:text-foreground"
          >
            {action.label}
            <ArrowRightIcon className="size-3.5 transition-transform group-hover:translate-x-0.5" />
          </Link>
        )}
      </header>
      {children}
    </section>
  );
}

/** One thing to act on: what it is, why it matters, and the way to do it. */
export function TaskRow({
  icon: Icon,
  title,
  detail,
  href,
  cta,
  tone = "default",
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: React.ReactNode;
  detail?: React.ReactNode;
  href: string;
  cta: string;
  tone?: "default" | "brand";
}) {
  return (
    <li>
      <Link
        href={href}
        className="group flex items-center gap-4 px-5 py-3.5 transition-colors hover:bg-secondary/60"
      >
        <span
          className={cn(
            "flex size-9 shrink-0 items-center justify-center rounded-lg",
            tone === "brand" ? "bg-brand-soft text-brand-ink" : "bg-secondary text-muted-foreground",
          )}
        >
          <Icon className="size-4" />
        </span>
        <span className="grid min-w-0 flex-1">
          <span className="truncate text-sm font-medium">{title}</span>
          {detail && <span className="truncate text-xs text-muted-foreground">{detail}</span>}
        </span>
        <span className="hidden shrink-0 text-sm text-muted-foreground transition-colors group-hover:text-foreground sm:inline">
          {cta}
        </span>
        <ArrowRightIcon className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
      </Link>
    </li>
  );
}

export function TaskList({ children }: { children: React.ReactNode }) {
  return <ul className="divide-y border-t">{children}</ul>;
}

export function AllCaughtUp({ text }: { text: string }) {
  return (
    <p className="flex items-center gap-2 border-t px-5 py-5 text-sm text-muted-foreground">
      <CheckIcon className="size-4 text-brand-ink" /> {text}
    </p>
  );
}

const whenFmt = new Intl.DateTimeFormat("en", {
  weekday: "short",
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});
export const formatWhen = (iso: string) => whenFmt.format(new Date(iso));

export function ago(iso: string): string {
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000);
  return days <= 0 ? "today" : days === 1 ? "yesterday" : `${days} days ago`;
}
