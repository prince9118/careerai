import type { Metadata } from "next";

import { serverApi } from "@/lib/api/server";

import { ApplicationsTable } from "./applications-table";
import { ApplicationsFilters } from "./applications-filters";

export const metadata: Metadata = { title: "Applications" };

type Search = Record<string, string | string[] | undefined>;
const one = (sp: Search, k: string) => (typeof sp[k] === "string" && sp[k] ? (sp[k] as string) : undefined);

export default async function CompanyApplicationsPage({ searchParams }: PageProps<"/company/applications">) {
  const sp = await searchParams;
  const api = await serverApi();
  const [{ data: apps = [] }, { data: jobs = [] }] = await Promise.all([
    api.GET("/api/v1/company/applications", {
      params: {
        query: {
          job_id: one(sp, "job"),
          stage: one(sp, "stage") as never,
          sort: (one(sp, "sort") as "match" | "recent") ?? "recent",
        },
      },
    }),
    api.GET("/api/v1/company/jobs"),
  ]);

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Applications</h1>
        <p className="text-sm text-muted-foreground">
          Review applicants, move them through your pipeline, and schedule interviews.
        </p>
      </div>
      <ApplicationsFilters initial={sp} jobs={jobs.map((j) => ({ id: j.id, title: j.title }))} />
      <ApplicationsTable apps={apps} />
    </div>
  );
}
