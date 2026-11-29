import type { Metadata } from "next";
import Link from "next/link";
import { CalendarIcon } from "lucide-react";

import { CANDIDATE_STATUS, StatusBadge } from "@/components/applications/stage";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { serverApi } from "@/lib/api/server";
import { cn } from "@/lib/utils";

import { ContactRequestActions } from "./contact-request-actions";
import { WithdrawButton } from "./withdraw-button";

export const metadata: Metadata = { title: "Applications" };

const FLOW = ["submitted", "in_review", "interviewing", "offer", "hired"];
const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });
const dateTimeFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export default async function CandidateApplicationsPage() {
  const api = await serverApi();
  const [{ data: apps = [] }, { data: requests = [] }] = await Promise.all([
    api.GET("/api/v1/candidates/me/applications"),
    api.GET("/api/v1/candidates/me/contact-requests"),
  ]);
  const pending = requests.filter((r) => r.status === "pending");

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-4xl font-normal tracking-tight">Applications</h1>
        <p className="text-sm text-muted-foreground">Track every application and respond to companies.</p>
      </div>

      {pending.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Companies that want to talk to you</CardTitle>
            <CardDescription>
              Accepting shares your full profile and contact details with that company only.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="divide-y">
              {pending.map((r) => (
                <li key={r.id} className="grid gap-2 py-3 sm:grid-cols-[1fr_auto] sm:items-center">
                  <div>
                    <p className="font-medium">
                      {r.company_name}
                      {r.job_title ? ` · ${r.job_title}` : ""}
                    </p>
                    <p className="text-sm whitespace-pre-line text-muted-foreground">{r.message}</p>
                    <p className="text-xs text-muted-foreground">
                      Expires {dateFmt.format(new Date(r.expires_at))}
                    </p>
                  </div>
                  <ContactRequestActions requestId={r.id} company={r.company_name} />
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      {apps.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            No applications yet.{" "}
            <Link
              href="/candidate/recommendations"
              className="font-medium text-foreground underline-offset-4 hover:underline"
            >
              See jobs recommended for you
            </Link>
            .
          </CardContent>
        </Card>
      ) : (
        <ul className="stagger grid gap-3">
          {apps.map((a) => {
            const closed = ["hired", "not_selected", "withdrawn"].includes(a.status);
            const reachedIdx = FLOW.indexOf(a.status);
            return (
              <li key={a.id}>
                <Card>
                  <CardContent className="grid gap-3">
                    <div className="flex flex-wrap items-start gap-3">
                      <div className="min-w-0 flex-1">
                        <Link
                          href={`/candidate/jobs/${a.job.id}`}
                          className="font-medium underline-offset-4 hover:underline"
                        >
                          {a.job.title}
                        </Link>
                        <p className="text-sm text-muted-foreground">
                          {a.job.company_name} · applied {dateFmt.format(new Date(a.applied_at))}
                          {a.resume_filename ? ` · ${a.resume_filename}` : ""}
                        </p>
                      </div>
                      <StatusBadge status={a.status} />
                      {!closed && <WithdrawButton applicationId={a.id} jobTitle={a.job.title} />}
                    </div>
                    {reachedIdx >= 0 && (
                      <ol className="flex flex-wrap items-center gap-1 text-xs" aria-label="Progress">
                        {FLOW.map((s, i) => (
                          <li key={s} className="flex items-center gap-1">
                            <span
                              className={cn(
                                "rounded-full px-2 py-0.5",
                                i <= reachedIdx
                                  ? "bg-primary text-primary-foreground"
                                  : "bg-muted text-muted-foreground",
                              )}
                              aria-current={i === reachedIdx ? "step" : undefined}
                            >
                              {CANDIDATE_STATUS[s]}
                            </span>
                            {i < FLOW.length - 1 && <span className="text-muted-foreground">→</span>}
                          </li>
                        ))}
                      </ol>
                    )}
                    {a.upcoming_interviews.length > 0 && (
                      <ul className="grid gap-1 text-sm">
                        {a.upcoming_interviews.map((iv, i) => (
                          <li key={i} className="flex items-center gap-2">
                            <CalendarIcon className="size-4 text-muted-foreground" />
                            <span className="capitalize">{iv.kind}</span> interview ·{" "}
                            {dateTimeFmt.format(new Date(iv.scheduled_at))} ({iv.duration_min} min)
                            {iv.location_or_link && (
                              <a
                                href={iv.location_or_link}
                                className="underline"
                                target="_blank"
                                rel="noopener noreferrer nofollow"
                              >
                                details
                              </a>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                  </CardContent>
                </Card>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
