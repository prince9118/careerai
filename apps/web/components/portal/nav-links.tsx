"use client";

import {
  BarChart3Icon,
  BriefcaseBusinessIcon,
  Building2Icon,
  FileTextIcon,
  InboxIcon,
  LayoutDashboardIcon,
  ListChecksIcon,
  MessageSquareTextIcon,
  PanelLeftIcon,
  SettingsIcon,
  UserRoundIcon,
  UsersRoundIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useSyncExternalStore } from "react";

import { Logo } from "@/components/brand";
import { cn } from "@/lib/utils";

const ICONS = {
  dashboard: LayoutDashboardIcon,
  picks: InboxIcon,
  jobs: BriefcaseBusinessIcon,
  applications: ListChecksIcon,
  assistant: MessageSquareTextIcon,
  profile: UserRoundIcon,
  resume: FileTextIcon,
  settings: SettingsIcon,
  talent: UsersRoundIcon,
  analytics: BarChart3Icon,
  company: Building2Icon,
} as const;

export type NavIcon = keyof typeof ICONS;
export type NavItem = { href: string; label: string; icon: NavIcon; short?: string };

/** How many sections the phone tab bar shows; the rest live in the account menu. */
export const PHONE_TABS = 5;

function isActive(pathname: string | null, href: string): boolean {
  return !!pathname && (pathname === href || pathname.startsWith(`${href}/`));
}

/** Whether the sidebar is closed to icons; remembered on this device. */
const NARROW_KEY = "cp-sidebar";
const listeners = new Set<() => void>();
function useNarrow(): [boolean, (v: boolean) => void] {
  const narrow = useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => {
      try {
        return localStorage.getItem(NARROW_KEY) === "narrow";
      } catch {
        return false;
      }
    },
    () => false,
  );
  const set = (v: boolean) => {
    try {
      if (v) localStorage.setItem(NARROW_KEY, "narrow");
      else localStorage.removeItem(NARROW_KEY);
    } catch {
      // Storage blocked: it stays as it is on this page.
    }
    for (const l of listeners) l();
  };
  return [narrow, set];
}

function NavList({
  items,
  pathname,
  narrow,
}: {
  items: NavItem[];
  pathname: string | null;
  narrow: boolean;
}) {
  return (
    <nav aria-label="Main" className="flex flex-1 flex-col gap-1">
      {items.map(({ href, label, icon }) => {
        const Icon = ICONS[icon];
        const active = isActive(pathname, href);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            title={narrow ? label : undefined}
            className={cn(
              "group flex min-h-10 items-center rounded-xl text-[0.95rem] transition-[background-color,color] duration-200",
              narrow ? "justify-center" : "gap-3 px-3",
              active
                ? "bg-card font-medium text-foreground shadow-[0_1px_2px_rgb(0_0_0/0.06),0_0_0_1px_var(--border)]"
                : "text-muted-foreground hover:bg-card/70 hover:text-foreground",
            )}
          >
            <Icon
              className="size-[1.05rem] shrink-0 transition-transform duration-200 group-hover:scale-110"
              aria-hidden
            />
            <span className={narrow ? "sr-only" : undefined}>{label}</span>
          </Link>
        );
      })}
    </nav>
  );
}

type SidebarProps = {
  items: NavItem[];
  home: string;
  bell: React.ReactNode;
  account: React.ReactNode;
  footer?: React.ReactNode;
};

function SidebarFrame({
  items,
  home,
  bell,
  account,
  footer,
  pathname,
  narrow,
  onToggle,
}: SidebarProps & { pathname: string | null; narrow: boolean; onToggle?: () => void }) {
  return (
    <aside
      className={cn(
        "sticky top-0 hidden h-dvh shrink-0 flex-col py-4 transition-[width,padding] duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] md:flex",
        narrow ? "w-[4.5rem] px-2.5" : "w-64 px-3",
      )}
      data-collapsed={narrow || undefined}
    >
      <div className={cn("flex items-center pb-6", narrow ? "flex-col gap-3" : "justify-between pl-2")}>
        <Logo href={home} compact={narrow} />
        <div className={cn("flex items-center", narrow ? "flex-col gap-1" : "gap-0.5")}>
          {bell}
          <button
            type="button"
            onClick={onToggle}
            aria-label={narrow ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!narrow}
            title={narrow ? "Expand sidebar" : "Collapse sidebar"}
            className="grid size-9 place-items-center rounded-lg text-muted-foreground transition-colors hover:bg-card hover:text-foreground"
          >
            <PanelLeftIcon className="size-[1.05rem]" aria-hidden />
          </button>
        </div>
      </div>
      <NavList items={items} pathname={pathname} narrow={narrow} />
      <div
        className={cn(
          "mt-4 flex items-center gap-1 rounded-2xl border bg-card p-1.5 shadow-[0_1px_2px_rgb(0_0_0/0.04)]",
          narrow && "flex-col",
        )}
      >
        {account}
        {footer}
      </div>
    </aside>
  );
}

/** Desktop sidebar: the sections, the bell, a toggle to close it to icons, and the account. */
export function Sidebar(props: SidebarProps) {
  const pathname = usePathname();
  const [narrow, setNarrow] = useNarrow();
  return <SidebarFrame {...props} pathname={pathname} narrow={narrow} onToggle={() => setNarrow(!narrow)} />;
}

/** The same sidebar before the URL is known (Suspense fallback): no active state. */
export function StaticSidebar(props: SidebarProps) {
  return <SidebarFrame {...props} pathname={null} narrow={false} />;
}

/** Phone: the main sections in a tab bar at the bottom, one thumb away. */
export function PhoneTabs({ items }: { items: NavItem[] }) {
  const pathname = usePathname();
  const tabs = items.slice(0, PHONE_TABS);
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-40 grid border-t bg-background/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
      style={{ gridTemplateColumns: `repeat(${tabs.length}, minmax(0, 1fr))` }}
    >
      {tabs.map(({ href, label, short, icon }) => {
        const Icon = ICONS[icon];
        const active = isActive(pathname, href);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            title={label}
            className={cn(
              "flex min-h-14 flex-col items-center justify-center gap-1 py-2 text-xs",
              active ? "font-semibold text-foreground" : "text-muted-foreground",
            )}
          >
            <Icon className="size-5" aria-hidden />
            {short ?? label}
          </Link>
        );
      })}
    </nav>
  );
}
