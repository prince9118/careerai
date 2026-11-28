import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeftIcon, FileTextIcon, LockIcon } from "lucide-react";

import { StageBadge, stageLabel } from "@/components/applications/stage";
import { MatchBadge, MatchExplanation, SkillChips } from "@/components/matching/match-explanation";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { serverApi } from "@/lib/api/server";
import type { MatchOut } from "@/lib/api/types";
import { formatPeriod } from "@/lib/labels";

import { ApplicationAiCard } from "@/components/ai/ai-tools";

import { InterviewsCard } from "./interviews-card";
import { NotesCard } from "./notes-card";
import { StageActions } from "./stage-actions";

export const metadata: Metadata = { title: "Application" };

type Snapshot = {
  full_name?: string;
  email?: string;
  phone?: string | null;
  headline?: string | null;
  summary?: string | null;
  location?: { city?: string | null; country?: string | null };
  total_years?: number;
  experiences?: {
    title: string;
    company_name: string;
    start_date: string;
    end_date?: string | null;
    is_current?: boolean;
  }[];
  educations?: { institution: string; degree?: string | null; field_of_study?: string | null }[];
  skills?: { name: string; years?: number | null }[];
  salary_expectation?: { min: number; currency: string; period: string };
  deleted?: boolean;
};

const dateTimeFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export default async function CompanyApplicationPage({ params }: PageProps<"/company/applications/[id]">) {
  const { id } = await params;
  const { data: app } = await (
    await serverApi()
  ).GET("/api/v1/company/applications/{application_id}", {
    params: { path: { application_id: id } },
  });
  if (!app) notFound();
  const snap = app.snapshot as Snapshot;
  const match = app.match_explanation as unknown as (MatchOut & { band: string }) | null;

  return (
    <div className="grid gap-6">
      <Link
        href="/company/applications"
        className="inline-flex w-fit items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeftIcon className="size-4" /> All applications
      </Link>
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-semibold tracking-tight">{app.candidate.full_name}</h1>
          <p className="text-sm text-muted-foreground">
            Applied for{" "}
            <Link href={`/company/jobs/${app.job_id}`} className="underline-offset-4 hover:underline">
              {app.job_title}
            </Link>{" "}
            · {dateTimeFmt.format(new Date(app.applied_at))}
          </p>
        </div>
        <StageBadge stage={app.stage} />
        {match && <MatchBadge score={match.score} band={match.band} />}
      </div>

      <StageActions applicationId={app.id} allowed={app.allowed_transitions} />
      {app.stage === "rejected" && app.rejection_reason && (
        <p className="text-sm text-muted-foreground">
          Rejected: {app.rejection_reason.replace("_", " ")}
          {app.rejection_note ? ` · ${app.rejection_note}` : ""}
        </p>
      )}

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="grid content-start gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Candidate</CardTitle>
              <CardDescription>
                {app.access_active
                  ? "Submitted profile below; their live profile is available while access is active."
                  : "Access revoked: you see only what was submitted with this application."}
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 text-sm">
              {snap.deleted ? (
                <p className="text-muted-foreground">This candidate deleted their account.</p>
              ) : (
                <>
                  <dl className="grid grid-cols-[6rem_1fr] gap-x-3 gap-y-1">
                    <dt className="text-muted-foreground">Email</dt>
                    <dd>
                      <a href={`mailto:${snap.email}`} className="underline-offset-4 hover:underline">
                        {snap.email}
                      </a>
                    </dd>
                    {snap.phone && (
                      <>
                        <dt className="text-muted-foreground">Phone</dt>
                        <dd>{snap.phone}</dd>
                      </>
                    )}
                    <dt className="text-muted-foreground">Location</dt>
                    <dd>
                      {[snap.location?.city, snap.location?.country].filter(Boolean).join(", ") ||
                        "Not given"}
                    </dd>
                    <dt className="text-muted-foreground">Experience</dt>
                    <dd>{snap.total_years ?? 0} years</dd>
                    {snap.salary_expectation && (
                      <>
                        <dt className="text-muted-foreground">Expects</dt>
                        <dd>
                          {new Intl.NumberFormat(undefined, {
                            style: "currency",
                            currency: snap.salary_expectation.currency,
                            maximumFractionDigits: 0,
                          }).format(snap.salary_expectation.min)}{" "}
                          / {snap.salary_expectation.period}
                        </dd>
                      </>
                    )}
                  </dl>
                  {snap.summary && <p className="whitespace-pre-line">{snap.summary}</p>}
                  {snap.experiences && snap.experiences.length > 0 && (
                    <div className="grid gap-1">
                      <p className="font-medium">Experience</p>
                      {snap.experiences.map((e, i) => (
                        <p key={i}>
                          {e.title} · {e.company_name}{" "}
                          <span className="text-muted-foreground">
                            {formatPeriod(e.start_date, e.end_date, e.is_current)}
                          </span>
                        </p>
                      ))}
                    </div>
                  )}
                  {snap.skills && snap.skills.length > 0 && (
                    <SkillChips skills={snap.skills.map((s) => s.name)} />
                  )}
                  {snap.educations && snap.educations.length > 0 && (
                    <div className="grid gap-1">
                      <p className="font-medium">Education</p>
                      {snap.educations.map((e, i) => (
                        <p key={i}>
                          {[e.institution, e.degree, e.field_of_study].filter(Boolean).join(" · ")}
                        </p>
                      ))}
                    </div>
                  )}
                  <div className="flex flex-wrap gap-3">
                    {app.resume_id && app.candidate.candidate_id && (
                      <a
                        href={`/api/v1/company/candidates/${app.candidate.candidate_id}/resumes/${app.resume_id}/file`}
                        className="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 hover:bg-muted"
                      >
                        <FileTextIcon className="size-4" /> {app.resume_filename ?? "Resume"}
                      </a>
                    )}
                    {app.candidate.candidate_id && app.access_active && (
                      <Link
                        href={`/company/candidates/${app.candidate.candidate_id}`}
                        className="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 hover:bg-muted"
                      >
                        Live profile
                      </Link>
                    )}
                    {!app.access_active && (
                      <span className="inline-flex items-center gap-1 text-muted-foreground">
                        <LockIcon className="size-3.5" /> Live profile not shared
                      </span>
                    )}
                  </div>
                </>
              )}
            </CardContent>
          </Card>

          {app.cover_letter && (
            <Card>
              <CardHeader>
                <CardTitle>Note from the candidate</CardTitle>
              </CardHeader>
              <CardContent className="text-sm whitespace-pre-line">{app.cover_letter}</CardContent>
            </Card>
          )}

          <InterviewsCard
            applicationId={app.id}
            interviews={app.interviews}
            closed={app.allowed_transitions.length === 0}
          />
          <NotesCard applicationId={app.id} notes={app.notes} />
        </div>

        <aside className="grid content-start gap-6">
          {!snap.deleted && <ApplicationAiCard applicationId={app.id} />}
          {match && (
            <Card>
              <CardHeader>
                <CardTitle>Why they match</CardTitle>
                <CardDescription>Scored when they applied.</CardDescription>
              </CardHeader>
              <CardContent>
                <MatchExplanation match={match} />
              </CardContent>
            </Card>
          )}
          <Card>
            <CardHeader>
              <CardTitle>History</CardTitle>
            </CardHeader>
            <CardContent>
              <ol className="grid gap-2 text-sm">
                {app.timeline.map((e, i) => (
                  <li key={i} className="grid">
                    <span>
                      {e.from_stage ? `${stageLabel(e.from_stage)} → ` : ""}
                      <span className="font-medium">{stageLabel(e.to_stage)}</span>
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {e.actor_type === "candidate" ? "Candidate" : (e.actor_name ?? "System")} ·{" "}
                      {dateTimeFmt.format(new Date(e.at))}
                      {e.reason ? ` · ${e.reason}` : ""}
                    </span>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  );
}
