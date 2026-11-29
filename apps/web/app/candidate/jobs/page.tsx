import type { Metadata } from "next";
import Link from "next/link";

import { JobCard } from "@/components/jobs/job-card";
import { Card, CardContent } from "@/components/ui/card";
import { serverApi } from "@/lib/api/server";
import { cn } from "@/lib/utils";

import { JobFilters } from "./job-filters";

export const metadata: Metadata = { title: "Jobs" };

type Search = Record<string, string | string[] | undefined>;

function one(sp: Search, k: string): string | undefined {
  const v = sp[k];
  return typeof v === "string" && v ? v : undefined;
}

export default async function CandidateJobsPage({ searchParams }: PageProps<"/candidate/jobs">) {
  const sp = await searchParams;
  const savedView = one(sp, "view") === "saved";
  const api = await serverApi();

  let jobs, nextCursor: string | null | undefined;
  if (savedView) {
    jobs = (await api.GET("/api/v1/candidates/me/saved-jobs")).data ?? [];
  } else {
    const { data } = await api.GET("/api/v1/jobs", {
      params: {
        query: {
          q: one(sp, "q"),
          work_mode: one(sp, "work_mode") as never,
          country: one(sp, "country"),
          employment_type: one(sp, "employment_type") as never,
          seniority: one(sp, "seniority") as never,
          cursor: one(sp, "cursor"),
          limit: 20,
        },
      },
    });
    jobs = data?.items ?? [];
    nextCursor = data?.next_cursor;
  }

  const nextParams = new URLSearchParams(
    Object.entries(sp).filter((e): e is [string, string] => typeof e[1] === "string" && e[0] !== "cursor"),
  );
  if (nextCursor) nextParams.set("cursor", nextCursor);

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-4xl font-normal tracking-tight">Jobs</h1>
          <p className="text-sm text-muted-foreground">Browse open roles from companies on CareerPilot.</p>
        </div>
        <nav className="flex gap-1" aria-label="Job views">
          {[
            { href: "/candidate/jobs", label: "All jobs", active: !savedView },
            { href: "/candidate/jobs?view=saved", label: "Saved", active: savedView },
          ].map((t) => (
            <Link
              key={t.href}
              href={t.href}
              aria-current={t.active ? "page" : undefined}
              className={cn(
                "rounded-md px-3 py-1.5 text-sm",
                t.active ? "bg-muted font-medium" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {t.label}
            </Link>
          ))}
        </nav>
      </div>

      {!savedView && <JobFilters initial={sp} />}

      {jobs.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            {savedView ? "You haven't saved any jobs yet." : "No jobs match these filters."}
          </CardContent>
        </Card>
      ) : (
        <ul className="stagger grid gap-3">
          {jobs.map((job) => (
            <li key={job.id}>
              <JobCard job={job} />
            </li>
          ))}
        </ul>
      )}

      {nextCursor && (
        <Link
          href={`/candidate/jobs?${nextParams.toString()}`}
          className="mx-auto rounded-lg border px-4 py-2 text-sm hover:bg-muted"
        >
          More jobs
        </Link>
      )}
    </div>
  );
}
