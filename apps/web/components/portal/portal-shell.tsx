import Link from "next/link";
import { Suspense } from "react";

import { Logo } from "@/components/brand";
import { NotificationsBell } from "@/components/notifications-bell";
import { ThemeToggle } from "@/components/theme-toggle";
import { Skeleton } from "@/components/ui/skeleton";
import { getMe, serverApi } from "@/lib/api/server";
import { cn } from "@/lib/utils";

import { MobileNav, NavLinks, StaticNavLinks, type NavItem } from "./nav-links";
import { PortalGate, type Portal } from "./portal-gate";
import { UserMenu } from "./user-menu";

export type PrimaryAction = { href: string; label: string };

/**
 * App frame: a quiet sidebar on the page tone, and the work in a lighter panel beside it.
 * Static chrome renders at once; everything that reads the session streams in behind
 * Suspense boundaries (required with Cache Components).
 */
export function PortalShell({
  portal,
  nav,
  action,
  children,
}: {
  portal: Portal;
  nav: NavItem[];
  action: PrimaryAction;
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-h-svh flex-1 bg-sidebar">
      <aside className="sticky top-0 hidden h-svh w-60 shrink-0 flex-col p-3 lg:flex">
        <div className="px-3 pt-2 pb-6">
          <Logo href={`/${portal}/dashboard`} />
        </div>
        {/* usePathname() is request data on dynamic routes, so it needs a boundary. */}
        <Suspense fallback={<StaticNavLinks items={nav} />}>
          <NavLinks items={nav} />
        </Suspense>
        <div className="mt-auto flex items-center gap-1 rounded-xl bg-card p-1.5 ring-1 ring-border">
          <Suspense fallback={<Skeleton className="h-10 flex-1" />}>
            <UserMenu />
          </Suspense>
          <ThemeToggle />
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col lg:py-2 lg:pr-2">
        <div className="relative flex flex-1 flex-col bg-card lg:rounded-2xl lg:ring-1 lg:ring-border">
          <header className="sticky top-0 z-20 flex h-14 items-center gap-2 border-b bg-card/85 px-3 backdrop-blur-xl sm:px-5 lg:rounded-t-2xl">
            <Suspense fallback={null}>
              <MobileNav items={nav} footer={<ThemeToggle />} />
            </Suspense>
            <Logo href={`/${portal}/dashboard`} className="mr-2 text-lg lg:hidden" />
            <Suspense fallback={null}>
              <ContextChip portal={portal} />
            </Suspense>
            <div className="ml-auto flex items-center gap-2">
              <NotificationsBell portal={portal} />
              <Link
                href={action.href}
                className="hidden h-9 items-center rounded-lg bg-primary px-3.5 text-sm font-medium text-primary-foreground shadow-glow-sm transition-[transform,box-shadow] hover:-translate-y-px hover:shadow-[0_10px_28px_-10px_var(--glow-strong)] sm:inline-flex"
              >
                {action.label}
              </Link>
            </div>
          </header>
          <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:px-8 sm:py-10">
            <Suspense fallback={<PageSkeleton />}>
              <div className="animate-fade-up">
                <PortalGate portal={portal}>{children}</PortalGate>
              </div>
            </Suspense>
          </main>
        </div>
      </div>
    </div>
  );
}

/** What this workspace is about: the candidate's search, or the company. */
async function ContextChip({ portal }: { portal: Portal }) {
  const chip =
    "hidden h-9 max-w-md items-center gap-2 truncate rounded-lg px-3 text-sm ring-1 ring-border transition-colors hover:bg-secondary md:inline-flex";
  if (portal === "company") {
    const me = await getMe();
    if (!me?.company) return null;
    return (
      <Link href="/company/profile" className={chip}>
        <span className="truncate font-medium">{me.company.name}</span>
        <span className="text-muted-foreground capitalize">· {me.company.role}</span>
      </Link>
    );
  }
  const { data: prefs } = await (await serverApi()).GET("/api/v1/candidates/me/preferences");
  const titles = prefs?.desired_titles ?? [];
  const modes = (prefs?.work_modes ?? []).map((m) =>
    m === "onsite" ? "On-site" : m[0]!.toUpperCase() + m.slice(1),
  );
  const summary = [
    titles.length ? `${titles[0]}${titles.length > 1 ? ` +${titles.length - 1}` : ""}` : null,
    modes.length ? modes.join(" / ") : null,
  ].filter(Boolean);
  return (
    <Link href="/candidate/profile" className={cn(chip)}>
      <span className="text-muted-foreground">Your search</span>
      <span className="truncate font-medium">
        {summary.length ? summary.join(" · ") : "Set your preferences"}
      </span>
    </Link>
  );
}

function PageSkeleton() {
  return (
    <div className="grid gap-4">
      <Skeleton className="h-8 w-64" />
      <Skeleton className="h-40 w-full" />
    </div>
  );
}
