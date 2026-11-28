import { PortalShell } from "@/components/portal/portal-shell";

// Further routes (profile, resume, jobs, recommendations, assistant, applications,
// settings) are added to the nav as their milestones land.
const NAV = [{ href: "/candidate/dashboard", label: "Dashboard" }];

export default function CandidateLayout({ children }: LayoutProps<"/candidate">) {
  return (
    <PortalShell portal="candidate" nav={NAV}>
      {children}
    </PortalShell>
  );
}
