import type { Metadata } from "next";

import { JobForm } from "@/components/jobs/job-form";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export const metadata: Metadata = { title: "New job" };

export default function NewJobPage() {
  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">New job</h1>
        <p className="text-sm text-muted-foreground">
          Start with the details. You&apos;ll confirm skill requirements before publishing.
        </p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Job details</CardTitle>
          <CardDescription>Jobs are saved as drafts until you publish them.</CardDescription>
        </CardHeader>
        <CardContent>
          <JobForm />
        </CardContent>
      </Card>
    </div>
  );
}
