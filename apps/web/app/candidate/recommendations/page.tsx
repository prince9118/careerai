import type { Metadata } from "next";
import Link from "next/link";

import { Panel } from "@/components/dashboard/parts";
import { MatchesView } from "@/components/matching/matches-view";
import { buttonVariants } from "@/components/ui/button";
import { serverApi } from "@/lib/api/server";

export const metadata: Metadata = { title: "Your matches" };

export default async function RecommendationsPage() {
  const api = await serverApi();
  const [{ data: matches = [] }, { data: setAside = [] }, { data: gap }, { data: profile }] =
    await Promise.all([
      api.GET("/api/v1/candidates/me/recommendations", { params: { query: { limit: 30 } } }),
      api.GET("/api/v1/candidates/me/recommendations/set-aside"),
      api.GET("/api/v1/candidates/me/skill-gap"),
      api.GET("/api/v1/candidates/me/profile"),
    ]);
  const thin = (profile?.completeness ?? 0) < 50;

  return (
    <div className="grid grid-cols-1 gap-8">
      <header>
        <h1 className="text-4xl font-normal sm:text-5xl">Your matches</h1>
        <p className="mt-2 max-w-prose text-muted-foreground">
          Jobs picked for you, with the reasons. Jobs that break one of your rules never appear here.
        </p>
        <p className="mt-3 text-sm text-muted-foreground">
          {matches.length} kept, {setAside.length} set aside. Ranked by skills, experience, role, location and
          your preferences.
        </p>
      </header>

      {thin && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border bg-card p-4 text-sm">
          <span>
            Your profile is {profile?.completeness ?? 0}% complete. Add skills and preferences for sharper
            matches.
          </span>
          <Link href="/candidate/profile" className={buttonVariants({ size: "sm" })}>
            Complete profile
          </Link>
        </div>
      )}

      <MatchesView matches={matches} setAside={setAside} />

      {gap && gap.gaps.length > 0 && (
        <Panel title="Skills to grow">
          <ul className="divide-y border-t">
            {gap.gaps.slice(0, 6).map((g) => (
              <li key={g.skill} className="grid gap-0.5 px-5 py-3 text-sm">
                <span className="font-medium">
                  {g.skill}{" "}
                  <span className="text-xs font-normal text-muted-foreground">
                    {g.importance === "required" ? "often required" : "nice to have"}
                  </span>
                </span>
                {g.jobs_unlocked.length > 0 && (
                  <span className="text-xs text-muted-foreground">
                    Would improve {g.jobs_unlocked.length} match{g.jobs_unlocked.length === 1 ? "" : "es"},
                    e.g. {g.jobs_unlocked[0]!.title} ({Math.round(g.jobs_unlocked[0]!.score_before * 100)} →{" "}
                    {Math.round(g.jobs_unlocked[0]!.score_after * 100)})
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  );
}
