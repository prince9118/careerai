import type { Metadata } from "next";

import { getMe, serverApi } from "@/lib/api/server";

import { SettingsTabs } from "./settings-tabs";

export const metadata: Metadata = { title: "Settings" };

export default async function CompanySettingsPage() {
  const me = await getMe();
  if (!me?.company) return null; // PortalGate has already redirected
  const isAdmin = me.company.role === "admin";
  const api = await serverApi();

  const [members, invitations, audit] = await Promise.all([
    api.GET("/api/v1/company/members"),
    isAdmin ? api.GET("/api/v1/company/invitations") : Promise.resolve({ data: undefined }),
    isAdmin
      ? api.GET("/api/v1/company/audit-logs", { params: { query: { limit: 50 } } })
      : Promise.resolve({ data: undefined }),
  ]);

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-muted-foreground">Manage your team and review account activity.</p>
      </div>
      <SettingsTabs
        meId={me.id}
        isAdmin={isAdmin}
        members={members.data ?? []}
        invitations={invitations.data ?? []}
        audit={audit.data?.items ?? []}
      />
    </div>
  );
}
