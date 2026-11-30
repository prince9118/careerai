import type { Metadata } from "next";
import Link from "next/link";
import { CalendarClockIcon, EyeOffIcon, FileUpIcon, MailCheckIcon, UserRoundPenIcon } from "lucide-react";

import { CANDIDATE_STATUS } from "@/components/applications/stage";
import { AllCaughtUp, Panel, TaskList, TaskRow, formatWhen } from "@/components/dashboard/parts";
import { MatchBadge } from "@/components/matching/match-explanation";
import { getMe, serverApi } from "@/lib/api/server";
import { COMPLETENESS_LABELS } from "@/lib/labels";

export const metadata: Metadata = { title: "Dashboard" };

const ACTIVE = ["submitted", "in_review", "interviewing", "offer"] as const;

export default async function CandidateDashboard() {
  const me = await getMe();
  if (!me) return null; // PortalGate has already redirected
  const api = await serverApi();
  const [
    { data: profile },
    { data: apps = [] },
    { data: picks = [] },
    { data: saved = [] },
    { data: resumes = [] },
  ] = await Promise.all([
    api.GET("/api/v1/candidates/me/profile"),
    api.GET("/api/v1/candidates/me/applications"),
    api.GET("/api/v1/candidates/me/recommendations", { params: { query: { limit: 3 } } }),
    api.GET("/api/v1/candidates/me/saved-jobs"),
    api.GET("/api/v1/candidates/me/resumes"),
  ]);

  const firstName = me.full_name.split(" ")[0];
  const interviews = apps
    .flatMap((a) => a.upcoming_interviews.map((iv) => ({ ...iv, job: a.job })))
    .sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at));
  const active = apps.filter((a) => (ACTIVE as readonly string[]).includes(a.status));
  const counts = Object.fromEntries(ACTIVE.map((s) => [s, apps.filter((a) => a.status === s).length]));
  const missing = (profile?.completeness_missing ?? []).filter((k) => k !== "resume");
  const discoverable = me.candidate?.visibility === "discoverable";

  const summary = [
    `${active.length} active application${active.length === 1 ? "" : "s"}`,
    interviews.length ? `${interviews.length} upcoming interview${interviews.length === 1 ? "" : "s"}` : null,
    profile ? `profile ${profile.completeness}% complete` : null,
  ].filter(Boolean);

  return (
    <div className="grid grid-cols-1 gap-8">
      <header>
        <h1 className="text-4xl sm:text-5xl font-normal">
          Good to see you, <em>{firstName}</em>.
        </h1>
        <p className="mt-2 text-muted-foreground">{summary.join(" · ")}</p>
      </header>

      <Panel title="Needs you">
        {(() => {
          const rows = [
            ...interviews
              .slice(0, 3)
              .map((iv) => (
                <TaskRow
                  key={`iv-${iv.job.id}-${iv.round}`}
                  icon={CalendarClockIcon}
                  tone="brand"
                  title={`${iv.kind[0]!.toUpperCase()}${iv.kind.slice(1)} interview · ${iv.job.title}`}
                  detail={`${formatWhen(iv.scheduled_at)}${iv.location_or_link ? ` · ${iv.location_or_link}` : ""}`}
                  href="/candidate/applications"
                  cta="Details"
                />
              )),
            !me.email_verified && (
              <TaskRow
                key="verify"
                icon={MailCheckIcon}
                title="Verify your email"
                detail="Check your inbox for the link we sent."
                href="/candidate/settings"
                cta="Settings"
              />
            ),
            resumes.length === 0 && (
              <TaskRow
                key="resume"
                icon={FileUpIcon}
                title="Upload your resume"
                detail="AI drafts your profile from it, and you approve every change."
                href="/candidate/resume"
                cta="Upload"
              />
            ),
            missing.length > 0 && (
              <TaskRow
                key="profile"
                icon={UserRoundPenIcon}
                title={`Finish your profile (${profile?.completeness ?? 0}%)`}
                detail={missing.map((k) => COMPLETENESS_LABELS[k] ?? k).join(" · ")}
                href="/candidate/profile"
                cta="Complete"
              />
            ),
            !discoverable && (
              <TaskRow
                key="visible"
                icon={EyeOffIcon}
                title="Your profile is private"
                detail="Companies can't find you until you make it discoverable (still anonymous)."
                href="/candidate/settings"
                cta="Privacy"
              />
            ),
          ].filter(Boolean);
          return rows.length ? <TaskList>{rows}</TaskList> : <AllCaughtUp text="You're all caught up." />;
        })()}
      </Panel>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Panel title="Top picks for you" action={{ href: "/candidate/recommendations", label: "See all" }}>
          {picks.length === 0 ? (
            <p className="border-t px-5 py-5 text-sm text-muted-foreground">
              No matches yet. Add skills and preferences, and new roles will appear here.
            </p>
          ) : (
            <ul className="divide-y border-t">
              {picks.map(({ job, match }) => (
                <li key={job.id}>
                  <Link
                    href={`/candidate/jobs/${job.id}`}
                    className="group grid min-w-0 grid-cols-1 gap-1 px-5 py-4 transition-colors hover:bg-secondary/60"
                  >
                    <span className="flex min-w-0 items-start justify-between gap-3">
                      <span className="min-w-0">
                        <span className="block truncate font-medium group-hover:underline">{job.title}</span>
                        <span className="text-sm text-muted-foreground">{job.company.name}</span>
                      </span>
                      <span className="shrink-0 whitespace-nowrap">
                        <MatchBadge score={match.score} band={match.band} />
                      </span>
                    </span>
                    {match.highlights[0] && (
                      <span className="text-xs text-muted-foreground">{match.highlights[0]}</span>
                    )}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <div className="grid content-start gap-6">
          <Panel title="Applications" action={{ href: "/candidate/applications", label: "Track" }}>
            <dl className="grid border-t">
              {ACTIVE.map((s) => (
                <div key={s} className="flex items-center justify-between px-5 py-2.5 text-sm">
                  <dt className="text-muted-foreground">{CANDIDATE_STATUS[s] ?? s}</dt>
                  <dd className="font-medium tabular-nums">{counts[s]}</dd>
                </div>
              ))}
            </dl>
          </Panel>
          <Panel title="Saved jobs" action={{ href: "/candidate/jobs?view=saved", label: "Open" }}>
            <p className="border-t px-5 py-4 text-sm text-muted-foreground">
              {saved.length === 0
                ? "Save roles while you browse to compare them later."
                : `${saved.length} saved role${saved.length === 1 ? "" : "s"}, most recent: ${saved[0]!.title}.`}
            </p>
          </Panel>
        </div>
      </div>
    </div>
  );
}
