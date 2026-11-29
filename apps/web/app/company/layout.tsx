import { PortalShell } from "@/components/portal/portal-shell";
import type { NavItem } from "@/components/portal/nav-links";

const NAV: NavItem[] = [
  { href: "/company/dashboard", label: "Dashboard", icon: "dashboard" },
  { href: "/company/jobs", label: "Jobs", icon: "jobs" },
  { href: "/company/talent", label: "Talent", icon: "talent" },
  { href: "/company/applications", label: "Applications", icon: "applications" },
  { href: "/company/analytics", label: "Analytics", icon: "analytics" },
  { href: "/company/assistant", label: "Assistant", icon: "assistant" },
  { href: "/company/profile", label: "Profile", icon: "company" },
  { href: "/company/settings", label: "Settings", icon: "settings" },
];

export default function CompanyLayout({ children }: LayoutProps<"/company">) {
  return (
    <PortalShell portal="company" nav={NAV} action={{ href: "/company/jobs/new", label: "Post a job" }}>
      {children}
    </PortalShell>
  );
}
