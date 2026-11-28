import type { Metadata } from "next";

import { stageLabel } from "@/components/applications/stage";
import { BarList, ColumnChart } from "@/components/charts/bar-chart";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { serverApi } from "@/lib/api/server";

import { FunnelJobFilter } from "./funnel-job-filter";

export const metadata: Metadata = { title: "Analytics" };

const weekFmt = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });

export default async function AnalyticsPage({ searchParams }: PageProps<"/company/analytics">) {
  const sp = await searchParams;
  const jobId = typeof sp.job === "string" && sp.job ? sp.job : undefined;
  const api = await serverApi();
  const [{ data: overview }, { data: funnel }, { data: jobs = [] }] = await Promise.all([
    api.GET("/api/v1/company/analytics/overview"),
    api.GET("/api/v1/company/analytics/funnel", { params: { query: { job_id: jobId } } }),
    api.GET("/api/v1/company/analytics/jobs"),
  ]);
  if (!overview || !funnel) throw new Error("Failed to load analytics");

  const tiles = [
    { label: "Open jobs", value: overview.open_jobs },
    { label: "Applications", value: overview.total_applications },
    { label: "In pipeline", value: overview.active_pipeline },
    { label: "Hires", value: overview.hires },
    { label: "Avg. days to hire", value: overview.avg_days_to_hire ?? "–" },
  ];

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Hiring analytics</h1>
        <p className="text-sm text-muted-foreground">How candidates move through your pipeline.</p>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        {tiles.map((t) => (
          <Card key={t.label}>
            <CardHeader>
              <CardDescription>{t.label}</CardDescription>
              <CardTitle className="text-3xl tabular-nums">{t.value}</CardTitle>
            </CardHeader>
          </Card>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Funnel</CardTitle>
            <CardDescription>
              Applications that reached each stage. Hover for conversion and time in stage.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4">
            <FunnelJobFilter jobs={jobs.map((j) => ({ id: j.job_id, title: j.title }))} value={jobId ?? ""} />
            <BarList
              caption="Applications reaching each stage"
              data={funnel.stages.map((s) => ({
                label: stageLabel(s.stage),
                value: s.count,
                detail: [
                  s.conversion_from_prev != null
                    ? `${Math.round(s.conversion_from_prev * 100)}% from previous`
                    : null,
                  s.median_days_in_stage != null ? `median ${s.median_days_in_stage} days in stage` : null,
                ]
                  .filter(Boolean)
                  .join(", "),
              }))}
            />
            <p className="text-sm text-muted-foreground">
              {funnel.rejected} rejected · {funnel.withdrawn} withdrew
              {Object.keys(funnel.rejection_reasons).length > 0 &&
                ` · top rejection reason: ${Object.entries(funnel.rejection_reasons)
                  .sort((a, b) => b[1] - a[1])[0]![0]
                  .replace("_", " ")}`}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Applications per week</CardTitle>
            <CardDescription>Last 8 weeks.</CardDescription>
          </CardHeader>
          <CardContent>
            <ColumnChart
              caption="Applications per week"
              data={overview.applications_by_week.map((w) => ({
                label: weekFmt.format(new Date(w.week_start)),
                value: w.count,
              }))}
            />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>By job</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Job</TableHead>
                <TableHead className="text-right">Total</TableHead>
                {["applied", "screening", "shortlisted", "interviewing", "offer", "hired", "rejected"].map(
                  (s) => (
                    <TableHead key={s} className="hidden text-right md:table-cell">
                      {stageLabel(s)}
                    </TableHead>
                  ),
                )}
              </TableRow>
            </TableHeader>
            <TableBody>
              {jobs.map((j) => (
                <TableRow key={j.job_id}>
                  <TableCell>
                    {j.title} <span className="text-xs text-muted-foreground capitalize">· {j.status}</span>
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{j.total}</TableCell>
                  {["applied", "screening", "shortlisted", "interviewing", "offer", "hired", "rejected"].map(
                    (s) => (
                      <TableCell key={s} className="hidden text-right tabular-nums md:table-cell">
                        {j.by_stage[s] ?? 0}
                      </TableCell>
                    ),
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
