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
  const { data: members = [] } = await api.GET("/api/v1/company/members");
  const isAdmin = me.company.role === "admin";

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">{me.company.name}</h1>
        <Badge variant="secondary" className="capitalize">
          {me.company.role}
        </Badge>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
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
            <CardTitle className="text-3xl tabular-nums">0</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">Job posting arrives next.</CardContent>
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
          { title: "Job posting", body: "AI-assisted descriptions with confirmed requirements." },
          { title: "Talent discovery", body: "Semantic search over consenting candidates." },
          { title: "Ranked recommendations", body: "Explained candidate matches for each job." },
          { title: "Hiring pipeline", body: "Shortlist, interview and hire with full history." },
          { title: "Funnel analytics", body: "Conversion and time-in-stage per job." },
        ]}
      />
    </div>
  );
}
