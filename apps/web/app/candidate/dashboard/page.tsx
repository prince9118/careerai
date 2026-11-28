import type { Metadata } from "next";

import { Roadmap } from "@/components/portal/roadmap";
import { Badge } from "@/components/ui/badge";
import { CompletenessCard } from "@/components/candidate/completeness-card";
import { getMe, serverApi } from "@/lib/api/server";

export const metadata: Metadata = { title: "Dashboard" };

export default async function CandidateDashboard() {
  const me = await getMe();
  if (!me) return null; // PortalGate has already redirected
  const firstName = me.full_name.split(" ")[0];
  const { data: profile } = await (await serverApi()).GET("/api/v1/candidates/me/profile");

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">Welcome, {firstName}</h1>
        {!me.email_verified && <Badge variant="outline">Email not verified</Badge>}
        <Badge variant="secondary">
          Profile {me.candidate?.visibility === "discoverable" ? "discoverable" : "private"}
        </Badge>
      </div>
      {profile && <CompletenessCard profile={profile} />}
      <Roadmap
        title="Your CareerPilot"
        description="Your account is ready. These features are being rolled out next."
        items={[
          { title: "Secure account", body: "Sign-in, sessions and privacy defaults are active.", done: true },
          { title: "Profile & resume", body: "Experience, skills, preferences and resumes.", done: true },
          { title: "AI resume import", body: "Let AI draft your profile from your resume for review." },
          { title: "Job browsing", body: "Search, filter and save published roles.", done: true },
          { title: "Semantic search", body: "Search by meaning, not just keywords.", done: true },
          { title: "Recommendations", body: "Ranked, explained matches with skill gaps.", done: true },
          { title: "Career assistant", body: "Chat about roles, gaps and applications.", done: true },
          { title: "Applications", body: "Apply and track every application's status.", done: true },
        ]}
      />
    </div>
  );
}
