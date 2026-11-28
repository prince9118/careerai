import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeftIcon, LockIcon, UserRoundIcon } from "lucide-react";

import { MatchBadge, MatchExplanation, SkillChips } from "@/components/matching/match-explanation";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { serverApi } from "@/lib/api/server";

import { AiExplanation } from "@/components/ai/ai-tools";

import { ContactButton } from "./contact-button";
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
  const [{ data: c }, { data: companyJobs = [] }] = await Promise.all([
    api.GET("/api/v1/company/candidates/{candidate_id}", { params: { path: { candidate_id: id } } }),
    api.GET("/api/v1/company/jobs", { params: { query: { status: "published" } } }),
  ]);
  const jobs = companyJobs.map((j) => ({ id: j.id, title: j.title }));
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

      {c.full ? (
        <Card>
          <CardHeader>
            <CardTitle>{c.full.full_name}</CardTitle>
            <CardDescription>
              Shared with your company because they applied or accepted your request.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 text-sm">
            <p>
              <a href={`mailto:${c.full.email}`} className="underline-offset-4 hover:underline">
                {c.full.email}
              </a>
              {c.full.phone ? ` · ${c.full.phone}` : ""}
              {c.full.location_city ? ` · ${c.full.location_city}` : ""}
            </p>
            {c.full.summary && <p className="whitespace-pre-line">{c.full.summary}</p>}
            <div className="flex flex-wrap gap-2">
              {c.full.links.map((l) => (
                <a
                  key={l.url}
                  href={l.url}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                  className="rounded-lg border px-2.5 py-1 hover:bg-muted"
                >
                  {l.label}
                </a>
              ))}
              {c.full.resumes
                .filter((r) => r.is_primary)
                .map((r) => (
                  <a
                    key={r.id}
                    href={`/api/v1/company/candidates/${id}/resumes/${r.id}/file`}
                    className="rounded-lg border px-2.5 py-1 hover:bg-muted"
                  >
                    Resume: {r.filename}
                  </a>
                ))}
            </div>
            {c.full.experiences.length > 0 && (
              <ul className="grid gap-1">
                {c.full.experiences.map((e, i) => (
                  <li key={i}>
                    <span className="font-medium">{e.title}</span> · {e.company_name}
                  </li>
                ))}
              </ul>
            )}
            {c.applications.length > 0 && (
              <p className="text-muted-foreground">
                Applied to:{" "}
                {c.applications.map((a, i) => (
                  <span key={a.application_id}>
                    {i > 0 && ", "}
                    <Link
                      href={`/company/applications/${a.application_id}`}
                      className="underline-offset-4 hover:underline"
                    >
                      {a.job_title}
                    </Link>
                  </span>
                ))}
              </p>
            )}
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="flex flex-wrap items-center gap-3 text-sm">
            <LockIcon className="size-4 shrink-0 text-muted-foreground" />
            <p className="flex-1 text-muted-foreground">
              Name, contact details, employers and resume stay hidden until this candidate applies to one of
              your jobs or accepts a contact request.
            </p>
            <ContactButton candidateId={id} jobs={jobs} defaultJobId={jobId} />
          </CardContent>
        </Card>
      )}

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
                <div className="grid gap-3">
                  <MatchExplanation match={match} defaultOpen />
                  {jobId && <AiExplanation audience="company" jobId={jobId} candidateId={id} />}
                </div>
              </CardContent>
            </Card>
          )}
        </aside>
      </div>
    </div>
  );
}
