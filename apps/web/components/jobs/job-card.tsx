import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import type { JobCard as JobCardT } from "@/lib/api/types";

import { JobMeta } from "./job-meta";
import { SaveJobButton } from "./save-job-button";

const ago = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });

export function postedAgo(iso: string | null | undefined): string {
  if (!iso) return "";
  const days = Math.round((Date.now() - new Date(iso).getTime()) / 86_400_000);
  return days < 1 ? "today" : ago.format(-days, "day");
}

export function JobCard({ job, extra }: { job: JobCardT; extra?: React.ReactNode }) {
  return (
    <Card className="relative hover:-translate-y-0.5 hover:ring-brand/60">
      <CardContent className="flex gap-4">
        <div className="min-w-0 flex-1 grid gap-1.5">
          <div className="flex flex-wrap items-baseline gap-x-2">
            <Link
              href={`/candidate/jobs/${job.id}`}
              className="font-medium underline-offset-4 after:absolute after:inset-0 hover:underline"
            >
              {job.title}
            </Link>
            <span className="text-sm text-muted-foreground">
              {job.company.name} · {postedAgo(job.published_at)}
            </span>
          </div>
          <JobMeta
            workMode={job.work_mode}
            employmentType={job.employment_type}
            seniority={job.seniority}
            city={job.location_city}
            country={job.location_country}
            salary={job.salary}
          />
          {job.skills.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {job.skills.map((s) => (
                <Badge key={s} variant="secondary">
                  {s}
                </Badge>
              ))}
            </div>
          )}
          {extra}
        </div>
        <div className="relative z-10 shrink-0">
          <SaveJobButton jobId={job.id} saved={job.saved ?? false} />
        </div>
      </CardContent>
    </Card>
  );
}
