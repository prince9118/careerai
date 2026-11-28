import { PortalShell } from "@/components/portal/portal-shell";

const NAV = [
  { href: "/company/dashboard", label: "Dashboard" },
  { href: "/company/settings", label: "Settings" },
];

export default function CompanyLayout({ children }: LayoutProps<"/company">) {
  return (
    <PortalShell portal="company" nav={NAV}>
      {children}
    </PortalShell>
  );
}
