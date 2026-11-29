import type { Metadata } from "next";
import Link from "next/link";

import { JobCard } from "@/components/jobs/job-card";
import { MatchBadge, MatchExplanation } from "@/components/matching/match-explanation";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { serverApi } from "@/lib/api/server";

import { DismissButton } from "./dismiss-button";

export const metadata: Metadata = { title: "Recommendations" };

export default async function RecommendationsPage({ searchParams }: PageProps<"/candidate/recommendations">) {
  const rerank = (await searchParams).rank === "ai";
  const api = await serverApi();
  const [{ data: recs = [] }, { data: gap }, { data: profile }] = await Promise.all([
    api.GET("/api/v1/candidates/me/recommendations", { params: { query: { limit: 20, rerank } } }),
    api.GET("/api/v1/candidates/me/skill-gap"),
    api.GET("/api/v1/candidates/me/profile"),
  ]);
  const thin = (profile?.completeness ?? 0) < 50;

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-4xl font-normal tracking-tight">Recommended for you</h1>
          <p className="text-sm text-muted-foreground">
            {rerank
              ? "Our matching engine's top picks, re-ranked by AI. Needs AI processing allowed in Settings."
              : "Ranked by skills, experience, role, location and your preferences. Every match explains itself."}
          </p>
        </div>
        <Link
          href={rerank ? "/candidate/recommendations" : "/candidate/recommendations?rank=ai"}
          className={buttonVariants({ variant: "outline", size: "sm" })}
        >
          {rerank ? "Standard ranking" : "AI re-rank"}
        </Link>
      </div>

      {thin && (
        <Card>
          <CardContent className="flex flex-wrap items-center justify-between gap-3 text-sm">
            <span>
              Your profile is {profile?.completeness ?? 0}% complete. Add skills and preferences for sharper
              matches.
            </span>
            <Link href="/candidate/profile" className={buttonVariants({ size: "sm" })}>
              Complete profile
            </Link>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <ul className="stagger grid content-start gap-3">
          {recs.length === 0 && (
            <Card>
              <CardContent className="py-10 text-center text-sm text-muted-foreground">
                No recommendations yet. As companies publish jobs that fit you, they&apos;ll appear here.
              </CardContent>
            </Card>
          )}
          {recs.map(({ job, match }) => (
            <li key={job.id}>
              <JobCard
                job={job}
                extra={
                  <div className="relative z-10 mt-2 grid gap-2 border-t pt-3">
                    <div className="flex items-center justify-between gap-2">
                      <MatchBadge score={match.score} band={match.band} />
                      <DismissButton jobId={job.id} />
                    </div>
                    {typeof match.rerank?.reason === "string" && match.rerank.reason && (
                      <p className="text-xs text-muted-foreground">AI: {match.rerank.reason}</p>
                    )}
                    <MatchExplanation match={match} />
                  </div>
                }
              />
            </li>
          ))}
        </ul>

        <aside className="grid content-start gap-4">
          <Card>
            <CardHeader>
              <CardTitle>Skills to grow</CardTitle>
              <CardDescription>Gaps that show up most across your best-matching roles.</CardDescription>
            </CardHeader>
            <CardContent>
              {!gap || gap.gaps.length === 0 ? (
                <p className="text-sm text-muted-foreground">No common gaps right now.</p>
              ) : (
                <ol className="grid gap-3 text-sm">
                  {gap.gaps.slice(0, 6).map((g) => (
                    <li key={g.skill} className="grid gap-0.5">
                      <span className="font-medium">
                        {g.skill}{" "}
                        <span className="text-xs font-normal text-muted-foreground">
                          {g.importance === "required" ? "often required" : "nice to have"}
                        </span>
                      </span>
                      {g.jobs_unlocked.length > 0 && (
                        <span className="text-xs text-muted-foreground">
                          Would improve {g.jobs_unlocked.length} match
                          {g.jobs_unlocked.length === 1 ? "" : "es"}, e.g. {g.jobs_unlocked[0]!.title} (
                          {Math.round(g.jobs_unlocked[0]!.score_before * 100)} →{" "}
                          {Math.round(g.jobs_unlocked[0]!.score_after * 100)})
                        </span>
                      )}
                    </li>
                  ))}
                </ol>
              )}
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  );
}
