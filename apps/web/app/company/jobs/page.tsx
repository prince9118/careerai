import type { Metadata } from "next";
import Link from "next/link";
import { PlusIcon } from "lucide-react";

import { JobMeta } from "@/components/jobs/job-meta";
import { JobStatusBadge } from "@/components/jobs/job-status-badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { serverApi } from "@/lib/api/server";
import type { JobStatus } from "@/lib/api/types";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "Jobs" };

const TABS: { value: JobStatus | "all"; label: string }[] = [
  { value: "all", label: "Active" },
  { value: "draft", label: "Drafts" },
  { value: "published", label: "Published" },
  { value: "closed", label: "Closed" },
  { value: "archived", label: "Archived" },
];

export default async function CompanyJobsPage({ searchParams }: PageProps<"/company/jobs">) {
  const sp = await searchParams;
  const status = (typeof sp.status === "string" ? sp.status : "all") as JobStatus | "all";
  const q = typeof sp.q === "string" ? sp.q : undefined;
  const api = await serverApi();
  const { data: jobs = [] } = await api.GET("/api/v1/company/jobs", {
    params: { query: { status: status === "all" ? undefined : status, q } },
  });

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-4xl font-normal tracking-tight">Jobs</h1>
          <p className="text-sm text-muted-foreground">Draft, publish and manage your openings.</p>
        </div>
        <Link href="/company/jobs/new" className={buttonVariants()}>
          <PlusIcon /> New job
        </Link>
      </div>

      <nav className="flex flex-wrap gap-1" aria-label="Job status">
        {TABS.map((t) => (
          <Link
            key={t.value}
            href={t.value === "all" ? "/company/jobs" : `/company/jobs?status=${t.value}`}
            aria-current={status === t.value ? "page" : undefined}
            className={cn(
              "rounded-md px-3 py-1.5 text-sm",
              status === t.value ? "bg-muted font-medium" : "text-muted-foreground hover:text-foreground",
            )}
          >
            {t.label}
          </Link>
        ))}
      </nav>

      {jobs.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            No jobs here yet.{" "}
            <Link
              href="/company/jobs/new"
              className="font-medium text-foreground underline-offset-4 hover:underline"
            >
              Create your first job
            </Link>
            .
          </CardContent>
        </Card>
      ) : (
        <ul className="stagger grid gap-3">
          {jobs.map((job) => (
            <li key={job.id}>
              <Link
                href={`/company/jobs/${job.id}`}
                className="block rounded-xl focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
              >
                <Card className="transition-colors hover:bg-muted/40">
                  <CardContent className="flex flex-wrap items-start gap-4">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="font-medium">{job.title}</h2>
                        <JobStatusBadge status={job.status} />
                        {!job.requirements_confirmed_at && job.status === "draft" && (
                          <span className="text-xs text-amber-700 dark:text-amber-400">
                            Requirements not confirmed
                          </span>
                        )}
                      </div>
                      <JobMeta
                        workMode={job.work_mode}
                        employmentType={job.employment_type}
                        seniority={job.seniority}
                        city={job.location_city}
                        country={job.location_country}
                        salary={{
                          min: job.salary_min,
                          max: job.salary_max,
                          currency: job.salary_currency,
                          period: job.salary_period,
                        }}
                      />
                    </div>
                    <div className="text-right text-sm">
                      <p className="font-medium tabular-nums">{job.application_count}</p>
                      <p className="text-xs text-muted-foreground">applications</p>
                    </div>
                  </CardContent>
                </Card>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
