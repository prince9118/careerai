import { Suspense } from "react";

import { Logo } from "@/components/brand";
import { NotificationsBell } from "@/components/notifications-bell";
import { Skeleton } from "@/components/ui/skeleton";

import { NavLinks, StaticNavLinks, type NavItem } from "./nav-links";
import { PortalGate, type Portal } from "./portal-gate";
import { UserMenu } from "./user-menu";

/**
 * Static chrome renders instantly; everything that reads the session streams in
 * behind Suspense boundaries (required with Cache Components).
 */
export function PortalShell({
  portal,
  nav,
  children,
}: {
  portal: Portal;
  nav: NavItem[];
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-1 flex-col">
      <header className="sticky top-0 z-30 border-b border-border/70 bg-background/75 backdrop-blur-xl supports-[backdrop-filter]:bg-background/60">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
          <Logo href={`/${portal}/dashboard`} />
          {/* usePathname() is request data on dynamic routes, so it needs a boundary. */}
          <Suspense fallback={<StaticNavLinks items={nav} />}>
            <NavLinks items={nav} />
          </Suspense>
          <div className="ml-auto flex items-center gap-2">
            <NotificationsBell portal={portal} />
            <Suspense fallback={<Skeleton className="size-8 rounded-full" />}>
              <UserMenu />
            </Suspense>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-10 sm:px-6">
        <Suspense fallback={<PageSkeleton />}>
          <div className="animate-fade-up">
            <PortalGate portal={portal}>{children}</PortalGate>
          </div>
        </Suspense>
      </main>
    </div>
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
