import type { Metadata } from "next";

import { Roadmap } from "@/components/portal/roadmap";
import { Badge } from "@/components/ui/badge";
import { getMe } from "@/lib/api/server";

export const metadata: Metadata = { title: "Dashboard" };

export default async function CandidateDashboard() {
  const me = await getMe();
  if (!me) return null; // PortalGate has already redirected
  const firstName = me.full_name.split(" ")[0];

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">Welcome, {firstName}</h1>
        {!me.email_verified && <Badge variant="outline">Email not verified</Badge>}
        <Badge variant="secondary">
          Profile {me.candidate?.visibility === "discoverable" ? "discoverable" : "private"}
        </Badge>
      </div>
      <Roadmap
        title="Your CareerPilot"
        description="Your account is ready. These features are being rolled out next."
        items={[
          { title: "Secure account", body: "Sign-in, sessions and privacy defaults are active.", done: true },
          { title: "Profile & resume", body: "Upload a resume and let AI draft your profile for review." },
          { title: "Job discovery", body: "Semantic search across published roles." },
          { title: "Recommendations", body: "Ranked, explained matches with skill gaps." },
          { title: "Career assistant", body: "Chat about roles, gaps and applications." },
          { title: "Applications", body: "Apply and track every application's status." },
        ]}
      />
    </div>
  );
}
