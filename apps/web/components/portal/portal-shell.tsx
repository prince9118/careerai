import { Suspense } from "react";

import { Logo } from "@/components/brand";
import { NotificationsBell } from "@/components/notifications-bell";
import { ThemeToggle } from "@/components/theme-toggle";
import { Skeleton } from "@/components/ui/skeleton";

import { PHONE_TABS, PhoneTabs, Sidebar, StaticSidebar, type NavItem } from "./nav-links";
import { PortalGate, type Portal } from "./portal-gate";
import { UserMenu } from "./user-menu";

/**
 * The signed-in frame. Desktop: a sidebar on the page tone, and the work in a white panel
 * with a hairline border. Phone: a top bar and a tab bar at the bottom.
 * Static chrome renders at once; whatever reads the session or the URL streams in behind
 * Suspense boundaries (required with Cache Components).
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
  const home = `/${portal}/dashboard`;
  const overflow = nav.slice(PHONE_TABS);
  const account = (
    <Suspense fallback={<Skeleton className="h-10 flex-1 rounded-full" />}>
      <UserMenu extra={overflow} />
    </Suspense>
  );
  const sidebar = {
    items: nav,
    home,
    bell: <NotificationsBell portal={portal} />,
    account,
    footer: <ThemeToggle />,
  };

  return (
    <div className="flex min-h-dvh flex-1 bg-sidebar">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to content
      </a>
      {/* usePathname() is request data on dynamic routes, so it needs a boundary. */}
      <Suspense fallback={<StaticSidebar {...sidebar} />}>
        <Sidebar {...sidebar} />
      </Suspense>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-40 flex h-14 items-center justify-between gap-2 border-b bg-background/95 px-4 backdrop-blur md:hidden">
          <Logo href={home} />
          <div className="flex items-center gap-1">
            <NotificationsBell portal={portal} />
            <ThemeToggle />
            {account}
          </div>
        </header>
        <main
          id="main"
          tabIndex={-1}
          className="flex flex-1 flex-col bg-background pb-20 focus:outline-none md:my-3 md:mr-3 md:overflow-hidden md:rounded-3xl md:border md:pb-0 md:shadow-[0_1px_3px_rgb(0_0_0/0.04)]"
        >
          <div className="mx-auto w-full min-w-0 max-w-5xl flex-1 px-4 py-8 sm:px-10 sm:py-12">
            <Suspense fallback={<PageSkeleton />}>
              <div className="animate-fade-up">
                <PortalGate portal={portal}>{children}</PortalGate>
              </div>
            </Suspense>
          </div>
        </main>
        <Suspense fallback={null}>
          <PhoneTabs items={nav} />
        </Suspense>
      </div>
    </div>
  );
}

function PageSkeleton() {
  return (
    <div className="grid gap-4">
      <Skeleton className="h-10 w-72" />
      <Skeleton className="h-40 w-full" />
    </div>
  );
}
