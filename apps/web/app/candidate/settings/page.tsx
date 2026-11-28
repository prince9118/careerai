import type { Metadata } from "next";

import { serverApi } from "@/lib/api/server";

import { AccessGrantsCard } from "./access-grants-card";
import { AccountCard } from "./account-card";
import { BlockedCompaniesCard } from "./blocked-companies-card";
import { ConsentsCard } from "./consents-card";
import { PrivacyCard } from "./privacy-card";

export const metadata: Metadata = { title: "Settings" };

export default async function CandidateSettingsPage() {
  const api = await serverApi();
  const [privacy, consents, blocks, grants] = await Promise.all([
    api.GET("/api/v1/candidates/me/privacy"),
    api.GET("/api/v1/candidates/me/consents"),
    api.GET("/api/v1/candidates/me/blocked-companies"),
    api.GET("/api/v1/candidates/me/access-grants"),
  ]);
  if (!privacy.data) throw new Error("Failed to load settings");

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-muted-foreground">Control who can find you and how your data is used.</p>
      </div>
      <PrivacyCard privacy={privacy.data} consents={consents.data ?? []} />
      <ConsentsCard consents={consents.data ?? []} />
      <AccessGrantsCard grants={grants.data ?? []} />
      <BlockedCompaniesCard blocks={blocks.data ?? []} />
      <AccountCard />
    </div>
  );
}
