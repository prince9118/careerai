import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeftIcon, LockIcon, UserRoundIcon } from "lucide-react";

import { MatchBadge, MatchExplanation, SkillChips } from "@/components/matching/match-explanation";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { serverApi } from "@/lib/api/server";
import { SENIORITY, WORK_MODES, labelOf } from "@/lib/labels";

export const metadata: Metadata = { title: "Candidate" };

export default async function CompanyCandidatePage({
  params,
  searchParams,
}: PageProps<"/company/candidates/[id]">) {
  const { id } = await params;
  const sp = await searchParams;
  const jobId = typeof sp.job === "string" ? sp.job : undefined;
  const api = await serverApi();
  const { data: c } = await api.GET("/api/v1/company/candidates/{candidate_id}", {
    params: { path: { candidate_id: id } },
  });
  if (!c) notFound();

  let match = null;
  let jobTitle: string | null = null;
  if (jobId) {
    const [{ data: recs }, { data: job }] = await Promise.all([
      api.GET("/api/v1/company/jobs/{job_id}/recommended-candidates", {
        params: { path: { job_id: jobId }, query: { limit: 50 } },
      }),
      api.GET("/api/v1/company/jobs/{job_id}", { params: { path: { job_id: jobId } } }),
    ]);
    match = recs?.find((r) => r.candidate.candidate_id === id)?.match ?? null;
    jobTitle = job?.title ?? null;
  }

  return (
    <div className="grid gap-6">
      <Link
        href={jobId ? `/company/talent?job=${jobId}` : "/company/talent"}
        className="inline-flex w-fit items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeftIcon className="size-4" /> Back to talent
      </Link>
      <div className="flex flex-wrap items-center gap-4">
        <span className="flex size-12 items-center justify-center rounded-full bg-muted">
          <UserRoundIcon className="size-5 text-muted-foreground" />
        </span>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{c.title ?? "Candidate"}</h1>
          <p className="text-sm text-muted-foreground">
            {[
              c.seniority && labelOf(SENIORITY, c.seniority),
              `${c.total_years} years of experience`,
              c.country,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
      </div>

      <Card>
        <CardContent className="flex items-start gap-3 text-sm">
          <LockIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
          <p className="text-muted-foreground">
            Name, contact details, employers and resume stay hidden until this candidate applies to one of
            your jobs or accepts a contact request.
          </p>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <div className="grid content-start gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Experience</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="grid gap-2 text-sm">
                {c.recent_roles.map((r, i) => (
                  <li key={i}>
                    <span className="font-medium">{r.title}</span>
                    <span className="text-muted-foreground">
                      {r.industry ? ` · ${r.industry} company` : ""} · {r.years} yrs
                    </span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Skills</CardTitle>
            </CardHeader>
            <CardContent>
              <SkillChips skills={c.skills.map((s) => (s.years ? `${s.name} · ${s.years}y` : s.name))} />
            </CardContent>
          </Card>
          {c.education.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Education</CardTitle>
              </CardHeader>
              <CardContent className="text-sm">
                {c.education.map((e, i) => (
                  <p key={i}>{[e.degree, e.field_of_study].filter(Boolean).join(", ")}</p>
                ))}
              </CardContent>
            </Card>
          )}
        </div>
        <aside className="grid content-start gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Looking for</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              {c.work_modes.length
                ? c.work_modes.map((m) => labelOf(WORK_MODES, m)).join(", ")
                : "Any work mode"}{" "}
              · {c.job_search_status === "active" ? "actively looking" : "open to offers"}
            </CardContent>
          </Card>
          {match && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center justify-between gap-2">
                  Fit <MatchBadge score={match.score} band={match.band} />
                </CardTitle>
                {jobTitle && <CardDescription>For {jobTitle}</CardDescription>}
              </CardHeader>
              <CardContent>
                <MatchExplanation match={match} defaultOpen />
              </CardContent>
            </Card>
          )}
        </aside>
      </div>
    </div>
  );
}
