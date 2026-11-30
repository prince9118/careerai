import { PortalShell } from "@/components/portal/portal-shell";
import type { NavItem } from "@/components/portal/nav-links";

const NAV: NavItem[] = [
  { href: "/candidate/dashboard", label: "Dashboard", icon: "dashboard", short: "Home" },
  { href: "/candidate/recommendations", label: "For you", icon: "picks" },
  { href: "/candidate/jobs", label: "Jobs", icon: "jobs" },
  { href: "/candidate/applications", label: "Applications", icon: "applications", short: "Applied" },
  { href: "/candidate/assistant", label: "Assistant", icon: "assistant", short: "Chat" },
  { href: "/candidate/profile", label: "Profile", icon: "profile" },
  { href: "/candidate/resume", label: "Resume", icon: "resume" },
  { href: "/candidate/settings", label: "Settings", icon: "settings" },
];

export default function CandidateLayout({ children }: LayoutProps<"/candidate">) {
  return (
    <PortalShell portal="candidate" nav={NAV}>
      {children}
    </PortalShell>
  );
}
