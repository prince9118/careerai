import { PortalShell } from "@/components/portal/portal-shell";

const NAV = [
  { href: "/company/dashboard", label: "Dashboard" },
  { href: "/company/jobs", label: "Jobs" },
  { href: "/company/talent", label: "Talent" },
  { href: "/company/applications", label: "Applications" },
  { href: "/company/analytics", label: "Analytics" },
  { href: "/company/assistant", label: "Assistant" },
  { href: "/company/profile", label: "Profile" },
  { href: "/company/settings", label: "Settings" },
];

export default function CompanyLayout({ children }: LayoutProps<"/company">) {
  return (
    <PortalShell portal="company" nav={NAV}>
      {children}
    </PortalShell>
  );
}
