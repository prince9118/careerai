import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeftIcon } from "lucide-react";

import { JobForm } from "@/components/jobs/job-form";
import { JobStatusBadge } from "@/components/jobs/job-status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getMe, serverApi } from "@/lib/api/server";

import { JobActions } from "./job-actions";
import { RequirementsEditor } from "./requirements-editor";
import { TopMatches } from "./top-matches";

export const metadata: Metadata = { title: "Job" };

export default async function CompanyJobPage({ params, searchParams }: PageProps<"/company/jobs/[id]">) {
  const { id } = await params;
  const api = await serverApi();
  const [{ data: job }, me] = await Promise.all([
    api.GET("/api/v1/company/jobs/{job_id}", { params: { path: { job_id: id } } }),
    getMe(),
  ]);
  if (!job || !me?.company) notFound();
  const isAdmin = me.company.role === "admin";

  return (
    <div className="grid gap-6">
      <div className="grid gap-2">
        <Link
          href="/company/jobs"
          className="inline-flex w-fit items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeftIcon className="size-4" /> All jobs
        </Link>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight">{job.title}</h1>
          <JobStatusBadge status={job.status} />
        </div>
        <JobActions job={job} isAdmin={isAdmin} />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Requirements</CardTitle>
          <CardDescription>
            Confirmed requirements drive matching: required skills weigh most, preferred skills earn partial
            credit.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <RequirementsEditor job={job} />
        </CardContent>
      </Card>

      <TopMatches jobId={job.id} rerank={(await searchParams).rank === "ai"} />

      <Card>
        <CardHeader>
          <CardTitle>Details</CardTitle>
        </CardHeader>
        <CardContent>
          <JobForm job={job} />
        </CardContent>
      </Card>
    </div>
  );
}
