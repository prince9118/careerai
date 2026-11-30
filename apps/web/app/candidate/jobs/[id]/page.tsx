import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeftIcon, Building2Icon } from "lucide-react";

import { postedAgo } from "@/components/jobs/job-card";
import { JobMeta } from "@/components/jobs/job-meta";
import { Markdown } from "@/components/markdown";

import { ApplyPanel } from "./apply-panel";
import { AiExplanation, WritingTools } from "@/components/ai/ai-tools";
import { MatchBadge, MatchExplanation } from "@/components/matching/match-explanation";
import { SaveJobButton } from "@/components/jobs/save-job-button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { serverApi } from "@/lib/api/server";

export const metadata: Metadata = { title: "Job" };

export default async function CandidateJobPage({ params }: PageProps<"/candidate/jobs/[id]">) {
  const { id } = await params;
  const api = await serverApi();
  const [{ data: job }, { data: match }, { data: apps = [] }, { data: resumes = [] }] = await Promise.all([
    api.GET("/api/v1/jobs/{job_id}", { params: { path: { job_id: id } } }),
    api.GET("/api/v1/jobs/{job_id}/match", { params: { path: { job_id: id } } }),
    api.GET("/api/v1/candidates/me/applications"),
    api.GET("/api/v1/candidates/me/resumes"),
  ]);
  const applied = apps.find((a) => a.job.id === id);
  if (!job) notFound();
  const required = job.requirements.filter((r) => r.importance === "required");
  const preferred = job.requirements.filter((r) => r.importance === "preferred");
  const years =
    job.min_years != null && job.max_years != null
      ? `${job.min_years}–${job.max_years} years`
      : job.min_years != null
        ? `${job.min_years}+ years`
        : null;

  return (
    <div className="grid gap-6">
      <Link
        href="/candidate/jobs"
        className="inline-flex w-fit items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeftIcon className="size-4" /> All jobs
      </Link>
      <div className="flex flex-wrap items-start gap-4">
        <div className="min-w-0 flex-1 grid gap-2">
          <h1 className="text-4xl sm:text-5xl font-normal">{job.title}</h1>
          <p className="text-muted-foreground">
            {job.company.name} · posted {postedAgo(job.published_at)}
            {job.source_url && " · from their careers page"}
          </p>
          <JobMeta
            workMode={job.work_mode}
            employmentType={job.employment_type}
            seniority={job.seniority}
            city={job.location_city}
            country={job.location_country}
            salary={job.salary}
          />
        </div>
        <SaveJobButton jobId={job.id} saved={job.saved ?? false} />
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_18rem]">
        <Card>
          <CardContent>
            <Markdown>{job.description_md}</Markdown>
          </CardContent>
        </Card>
        <div className="grid content-start gap-6">
          {job && (
            <ApplyPanel
              jobId={job.id}
              companyName={job.company.name}
              appliedStatus={applied?.status ?? null}
              externalUrl={job.source_url}
              resumes={resumes}
              gated={!!match?.gated}
            />
          )}
          {!applied && (
            <div id="writing" className="scroll-mt-6">
              <WritingTools jobId={job.id} />
            </div>
          )}
          {match && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center justify-between gap-2">
                  Your match <MatchBadge score={match.score} band={match.band} />
                </CardTitle>
              </CardHeader>
              <CardContent>
                {match.gated ? (
                  <p className="text-sm text-muted-foreground">
                    This job conflicts with one of your dealbreakers (
                    {match.gated.replace("dealbreaker:", "")}).
                  </p>
                ) : (
                  <div className="grid gap-3">
                    <MatchExplanation match={match} />
                    <AiExplanation audience="candidate" jobId={job.id} />
                  </div>
                )}
              </CardContent>
            </Card>
          )}
          <Card>
            <CardHeader>
              <CardTitle>Requirements</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3 text-sm">
              {years && <p>Experience: {years}</p>}
              {required.length > 0 && (
                <div className="grid gap-1.5">
                  <p className="font-medium">Required</p>
                  <div className="flex flex-wrap gap-1">
                    {required.map((r) => (
                      <Badge key={r.skill_id}>
                        {r.name}
                        {r.min_years ? ` · ${r.min_years}y` : ""}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}
              {preferred.length > 0 && (
                <div className="grid gap-1.5">
                  <p className="font-medium">Nice to have</p>
                  <div className="flex flex-wrap gap-1">
                    {preferred.map((r) => (
                      <Badge key={r.skill_id} variant="secondary">
                        {r.name}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Building2Icon className="size-4" /> {job.company.name}
              </CardTitle>
            </CardHeader>
            <CardContent className="grid gap-2 text-sm text-muted-foreground">
              {(job.company.industry || job.company.size_range) && (
                <p>
                  {[job.company.industry, job.company.size_range && `${job.company.size_range} employees`]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              )}
              {job.company_description && (
                <p className="line-clamp-6 whitespace-pre-line">{job.company_description}</p>
              )}
              <Link
                href={`/candidate/jobs?q=${encodeURIComponent(job.company.name)}`}
                className="text-foreground underline-offset-4 hover:underline"
              >
                More jobs at {job.company.name}
              </Link>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
