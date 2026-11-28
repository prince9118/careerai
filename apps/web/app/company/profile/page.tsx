import type { Metadata } from "next";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getMe, serverApi } from "@/lib/api/server";

import { CompanyProfileForm } from "./company-profile-form";

export const metadata: Metadata = { title: "Company profile" };

export default async function CompanyProfilePage() {
  const me = await getMe();
  if (!me?.company) return null;
  const { data: company } = await (await serverApi()).GET("/api/v1/company/profile");
  if (!company) throw new Error("Failed to load company");
  const isAdmin = me.company.role === "admin";

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Company profile</h1>
        <p className="text-sm text-muted-foreground">
          Shown to candidates on your public company page and job posts.
        </p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{company.name}</CardTitle>
          <CardDescription>
            {isAdmin ? "Only admins can edit the company profile." : "Ask an admin to make changes."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <CompanyProfileForm company={company} readOnly={!isAdmin} />
        </CardContent>
      </Card>
    </div>
  );
}
