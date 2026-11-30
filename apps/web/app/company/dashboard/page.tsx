import type { Metadata } from "next";
import Link from "next/link";
import { CalendarClockIcon, FilePenLineIcon, InboxIcon, UserPlusIcon } from "lucide-react";

import { stageLabel } from "@/components/applications/stage";
import { AllCaughtUp, Panel, TaskList, TaskRow, ago, formatWhen } from "@/components/dashboard/parts";
import { getMe, serverApi } from "@/lib/api/server";

export const metadata: Metadata = { title: "Dashboard" };

const PIPELINE = ["applied", "screening", "shortlisted", "interviewing", "offer", "hired"] as const;

export default async function CompanyDashboard() {
  const me = await getMe();
  if (!me?.company) return null; // PortalGate has already redirected
  const api = await serverApi();
  const [
    { data: jobs = [] },
    { data: fresh = [] },
    { data: interviews = [] },
    { data: stats = [] },
    { data: members = [] },
  ] = await Promise.all([
    api.GET("/api/v1/company/jobs"),
    api.GET("/api/v1/company/applications", { params: { query: { stage: "applied", sort: "recent" } } }),
    api.GET("/api/v1/company/interviews"),
    api.GET("/api/v1/company/analytics/jobs"),
    api.GET("/api/v1/company/members"),
  ]);

  const open = jobs.filter((j) => j.status === "published");
  const drafts = jobs.filter((j) => j.status === "draft");
  // The endpoint already returns scheduled interviews from now on, soonest first.
  const upcoming = interviews.filter((iv) => iv.status === "scheduled");
  const byStage = Object.fromEntries(
    PIPELINE.map((s) => [s, stats.reduce((n, j) => n + (j.by_stage[s] ?? 0), 0)]),
  ) as Record<(typeof PIPELINE)[number], number>;
  const inPipeline = PIPELINE.slice(0, 5).reduce((n, s) => n + byStage[s], 0);
  const widest = Math.max(1, ...PIPELINE.map((s) => byStage[s]));

  const summary = [
    `${open.length} open job${open.length === 1 ? "" : "s"}`,
    `${inPipeline} in the pipeline`,
    upcoming.length ? `${upcoming.length} interview${upcoming.length === 1 ? "" : "s"} coming up` : null,
  ].filter(Boolean);

  return (
    <div className="grid grid-cols-1 gap-8">
      <header>
        <h1 className="text-4xl sm:text-5xl font-normal">{me.company.name}</h1>
        <p className="mt-2 text-muted-foreground">{summary.join(" · ")}</p>
      </header>

      <Panel title="Needs you">
        {(() => {
          const rows = [
            ...fresh
              .slice(0, 4)
              .map((a) => (
                <TaskRow
                  key={a.id}
                  icon={InboxIcon}
                  tone="brand"
                  title={`Review ${a.candidate.full_name}`}
                  detail={`${a.job_title} · applied ${ago(a.applied_at)}${a.match_score != null ? ` · ${Math.round(a.match_score * 100)}% match` : ""}`}
                  href={`/company/applications/${a.id}`}
                  cta="Review"
                />
              )),
            ...upcoming
              .slice(0, 3)
              .map((iv) => (
                <TaskRow
                  key={iv.id}
                  icon={CalendarClockIcon}
                  title={`Interview ${iv.candidate_name ?? "a candidate"}`}
                  detail={`${iv.job_title ?? "Role"} · ${formatWhen(iv.scheduled_at)}`}
                  href={`/company/applications/${iv.application_id}`}
                  cta="Open"
                />
              )),
            ...drafts
              .slice(0, 2)
              .map((j) => (
                <TaskRow
                  key={j.id}
                  icon={FilePenLineIcon}
                  title={`Publish “${j.title}”`}
                  detail="Draft · confirm requirements, then publish"
                  href={`/company/jobs/${j.id}`}
                  cta="Finish"
                />
              )),
            open.length === 0 && drafts.length === 0 && (
              <TaskRow
                key="first-job"
                icon={FilePenLineIcon}
                tone="brand"
                title="Post your first job"
                detail="AI drafts the description; you confirm the requirements."
                href="/company/jobs/new"
                cta="Start"
              />
            ),
            members.length < 2 && me.company?.role === "admin" && (
              <TaskRow
                key="team"
                icon={UserPlusIcon}
                title="Invite your team"
                detail="Recruiters can review applications and schedule interviews."
                href="/company/settings"
                cta="Invite"
              />
            ),
          ].filter(Boolean);
          return rows.length ? (
            <TaskList>{rows}</TaskList>
          ) : (
            <AllCaughtUp text="Nothing waiting on you. New applications will show up here." />
          );
        })()}
        {fresh.length > 4 && (
          <Link
            href="/company/applications"
            className="block border-t px-5 py-3 text-sm text-muted-foreground transition-colors hover:text-foreground"
          >
            {fresh.length - 4} more new application{fresh.length - 4 === 1 ? "" : "s"}
          </Link>
        )}
      </Panel>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <Panel title="Pipeline" action={{ href: "/company/analytics", label: "Analytics" }}>
          <figure className="border-t px-5 py-4">
            <ul className="grid gap-2.5" aria-label="Applications by stage">
              {PIPELINE.map((s) => (
                <li key={s} className="grid grid-cols-[6.5rem_1fr_2rem] items-center gap-3 text-sm">
                  <span className="text-muted-foreground">{stageLabel(s)}</span>
                  <span className="h-2 overflow-hidden rounded-full bg-secondary">
                    <span
                      className="block h-full origin-left animate-grow rounded-full bg-brand"
                      style={{ width: `${(byStage[s] / widest) * 100}%` }}
                    />
                  </span>
                  <span className="text-right font-medium tabular-nums">{byStage[s]}</span>
                </li>
              ))}
            </ul>
          </figure>
        </Panel>

        <Panel title="Open jobs" action={{ href: "/company/jobs", label: "All jobs" }}>
          {open.length === 0 ? (
            <p className="border-t px-5 py-5 text-sm text-muted-foreground">No open jobs right now.</p>
          ) : (
            <ul className="divide-y border-t">
              {open.slice(0, 6).map((j) => (
                <li key={j.id}>
                  <Link
                    href={`/company/jobs/${j.id}`}
                    className="group flex items-center justify-between gap-3 px-5 py-3 text-sm transition-colors hover:bg-secondary/60"
                  >
                    <span className="min-w-0 truncate font-medium group-hover:underline">{j.title}</span>
                    <span className="shrink-0 text-muted-foreground tabular-nums">
                      {j.application_count} applicant{j.application_count === 1 ? "" : "s"}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
}
