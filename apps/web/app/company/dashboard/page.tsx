import type { Metadata } from "next";
import Link from "next/link";

import { Roadmap } from "@/components/portal/roadmap";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getMe, serverApi } from "@/lib/api/server";

export const metadata: Metadata = { title: "Dashboard" };

export default async function CompanyDashboard() {
  const me = await getMe();
  if (!me?.company) return null; // PortalGate has already redirected
  const api = await serverApi();
  const [{ data: members = [] }, { data: jobs = [] }] = await Promise.all([
    api.GET("/api/v1/company/members"),
    api.GET("/api/v1/company/jobs"),
  ]);
  const openJobs = jobs.filter((j) => j.status === "published").length;
  const drafts = jobs.filter((j) => j.status === "draft").length;
  const isAdmin = me.company.role === "admin";

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-4xl font-normal tracking-tight">{me.company.name}</h1>
        <Badge variant="secondary" className="capitalize">
          {me.company.role}
        </Badge>
      </div>

      <div className="stagger grid gap-4 sm:grid-cols-3">
        <Card>
          <CardHeader>
            <CardDescription>Team members</CardDescription>
            <CardTitle className="text-3xl tabular-nums">{members.length}</CardTitle>
          </CardHeader>
          <CardContent>
            <Link href="/company/settings" className={buttonVariants({ variant: "outline", size: "sm" })}>
              {isAdmin ? "Manage team" : "View team"}
            </Link>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardDescription>Open jobs</CardDescription>
            <CardTitle className="text-3xl tabular-nums">{openJobs}</CardTitle>
          </CardHeader>
          <CardContent className="flex items-center gap-3 text-sm text-muted-foreground">
            <Link href="/company/jobs" className={buttonVariants({ variant: "outline", size: "sm" })}>
              Manage jobs
            </Link>
            {drafts > 0 && (
              <span>
                {drafts} draft{drafts === 1 ? "" : "s"}
              </span>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardDescription>Applications</CardDescription>
            <CardTitle className="text-3xl tabular-nums">0</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Pipeline tracking is on the roadmap.
          </CardContent>
        </Card>
      </div>

      <Roadmap
        title="Recruiting workspace"
        description="Your team workspace is ready. These features are being rolled out next."
        items={[
          {
            title: "Team & roles",
            body: "Invite recruiters and admins; every change is audited.",
            done: true,
          },
          { title: "Job posting", body: "Draft, confirm requirements, publish and close jobs.", done: true },
          { title: "AI job descriptions", body: "Generate descriptions and extract requirements with AI." },
          { title: "Talent discovery", body: "Semantic search over consenting candidates.", done: true },
          { title: "Ranked recommendations", body: "Explained candidate matches for each job.", done: true },
          { title: "Hiring pipeline", body: "Shortlist, interview and hire with full history.", done: true },
          { title: "Funnel analytics", body: "Conversion and time-in-stage per job.", done: true },
        ]}
      />
    </div>
  );
}
