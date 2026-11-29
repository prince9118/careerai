"use client";

import {
  BarChart3Icon,
  BriefcaseBusinessIcon,
  Building2Icon,
  FileTextIcon,
  InboxIcon,
  LayoutDashboardIcon,
  ListChecksIcon,
  MenuIcon,
  MessageSquareTextIcon,
  SettingsIcon,
  UserRoundIcon,
  UsersRoundIcon,
  XIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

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
export type NavItem = { href: string; label: string; icon: NavIcon };

function isActive(pathname: string | null, href: string): boolean {
  return !!pathname && (pathname === href || pathname.startsWith(`${href}/`));
}

function NavList({ items, pathname }: { items: NavItem[]; pathname: string | null }) {
  return (
    <ul className="grid gap-0.5">
      {items.map((item) => {
        const Icon = ICONS[item.icon];
        const active = isActive(pathname, item.href);
        return (
          <li key={item.href}>
            <Link
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex h-9 items-center gap-3 rounded-lg px-3 text-sm transition-colors",
                active
                  ? "bg-card font-medium text-foreground shadow-[0_1px_2px_oklch(0.3_0.03_60/0.08)] ring-1 ring-border"
                  : "text-muted-foreground hover:bg-card/60 hover:text-foreground",
              )}
            >
              <Icon className="size-4 shrink-0" aria-hidden />
              {item.label}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

/** Same links without active state: the Suspense fallback, which may not read the URL. */
export function StaticNavLinks({ items }: { items: NavItem[] }) {
  return (
    <nav aria-label="Main">
      <NavList items={items} pathname={null} />
    </nav>
  );
}

export function NavLinks({ items }: { items: NavItem[] }) {
  const pathname = usePathname();
  return (
    <nav aria-label="Main">
      <NavList items={items} pathname={pathname} />
    </nav>
  );
}

/** Small screens: the sidebar folds into a menu button in the top bar. */
export function MobileNav({ items, footer }: { items: NavItem[]; footer?: React.ReactNode }) {
  const pathname = usePathname();
  // Open on the page it was opened from; navigating anywhere closes it.
  const [openOn, setOpenOn] = useState<string | null>(null);
  const open = openOn !== null && openOn === pathname;
  const setOpen = (fn: (o: boolean) => boolean) => setOpenOn(fn(open) ? pathname : null);
  return (
    <div className="lg:hidden">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-controls="mobile-nav"
        aria-label={open ? "Close menu" : "Open menu"}
        className="flex size-9 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
      >
        {open ? <XIcon className="size-5" /> : <MenuIcon className="size-5" />}
      </button>
      {open && (
        <div
          id="mobile-nav"
          className="absolute inset-x-0 top-full z-30 animate-fade-in border-b bg-sidebar p-3 shadow-[0_12px_24px_-12px_oklch(0.3_0.03_60/0.25)]"
        >
          <nav aria-label="Main">
            <NavList items={items} pathname={pathname} />
          </nav>
          {footer && <div className="mt-3 border-t pt-3">{footer}</div>}
        </div>
      )}
    </div>
  );
}
