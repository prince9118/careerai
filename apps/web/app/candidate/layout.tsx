import { PortalShell } from "@/components/portal/portal-shell";

// Further routes (jobs, recommendations, assistant, applications) join as their
// milestones land.
const NAV = [
  { href: "/candidate/dashboard", label: "Dashboard" },
  { href: "/candidate/recommendations", label: "For you" },
  { href: "/candidate/jobs", label: "Jobs" },
  { href: "/candidate/applications", label: "Applications" },
  { href: "/candidate/assistant", label: "Assistant" },
  { href: "/candidate/profile", label: "Profile" },
  { href: "/candidate/resume", label: "Resume" },
  { href: "/candidate/settings", label: "Settings" },
];

export default function CandidateLayout({ children }: LayoutProps<"/candidate">) {
  return (
    <PortalShell portal="candidate" nav={NAV}>
      {children}
    </PortalShell>
  );
}
