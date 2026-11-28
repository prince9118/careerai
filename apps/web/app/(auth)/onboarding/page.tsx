import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getMe } from "@/lib/api/server";

import { CreateCompanyForm } from "./create-company-form";

export const metadata: Metadata = { title: "Get started" };

export default function OnboardingPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full" />}>
      <Onboarding />
    </Suspense>
  );
}

async function Onboarding() {
  const me = await getMe();
  if (!me) redirect("/login?next=/onboarding");
  // Candidate profile onboarding (resume import, preferences) arrives in Milestone 3.
  if (me.account_type === "candidate") redirect("/candidate/dashboard");
  if (me.company) redirect("/company/dashboard");

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">
          <h1>Set up your company</h1>
        </CardTitle>
        <CardDescription>
          You&apos;ll be the company admin and can invite recruiters next. Joining an existing team? Ask an
          admin there to send you an invitation instead.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <CreateCompanyForm />
      </CardContent>
    </Card>
  );
}
