import type { Metadata } from "next";

import { MatchExplanation } from "@/components/matching/match-explanation";
import { TalentCardView } from "@/components/matching/talent-card";
import { Card, CardContent } from "@/components/ui/card";
import { serverApi } from "@/lib/api/server";
import type { CandidateMatch, TalentCard, TalentSearchIn } from "@/lib/api/types";

import { TalentFilters } from "./talent-filters";

export const metadata: Metadata = { title: "Talent" };

type Search = Record<string, string | string[] | undefined>;
const one = (sp: Search, k: string) => (typeof sp[k] === "string" && sp[k] ? (sp[k] as string) : undefined);

export default async function TalentPage({ searchParams }: PageProps<"/company/talent">) {
  const sp = await searchParams;
  const api = await serverApi();
  const jobId = one(sp, "job");
  const { data: jobs = [] } = await api.GET("/api/v1/company/jobs");

  let matches: CandidateMatch[] | null = null;
  let cards: TalentCard[] = [];
  const hasQuery = ["q", "skills", "min_years", "seniority", "country", "work_mode"].some((k) => one(sp, k));

  if (jobId && !hasQuery) {
    const { data } = await api.GET("/api/v1/company/jobs/{job_id}/recommended-candidates", {
      params: { path: { job_id: jobId }, query: { limit: 30 } },
    });
    matches = data ?? [];
  } else if (hasQuery || !jobId) {
    const body: TalentSearchIn = {
      query: one(sp, "q") ?? null,
      job_id: jobId ?? null,
      skills: (one(sp, "skills") ?? "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      min_years: one(sp, "min_years") ? Number(one(sp, "min_years")) : null,
      seniority: (one(sp, "seniority") as TalentSearchIn["seniority"]) ?? null,
      country: one(sp, "country") ?? null,
      work_mode: (one(sp, "work_mode") as TalentSearchIn["work_mode"]) ?? null,
      limit: 30,
    };
    cards = (await api.POST("/api/v1/company/talent/search", { body })).data ?? [];
  }

  const suffix = jobId ? `?job=${jobId}` : "";
  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-4xl font-normal tracking-tight">Talent</h1>
        <p className="text-sm text-muted-foreground">
          Candidates who chose to be discoverable. You see an anonymous summary until a candidate applies or
          accepts your request.
        </p>
      </div>
      <TalentFilters
        initial={sp}
        jobs={jobs.filter((j) => j.status !== "archived").map((j) => ({ id: j.id, title: j.title }))}
      />

      {matches !== null ? (
        matches.length === 0 ? (
          <Empty />
        ) : (
          <ul className="stagger grid gap-3">
            {matches.map((m) => (
              <li key={m.candidate.candidate_id}>
                <TalentCardView
                  card={{
                    ...m.candidate,
                    match: { score: m.match.score, band: m.match.band, highlights: [] },
                  }}
                  href={`/company/candidates/${m.candidate.candidate_id}${suffix}`}
                >
                  <div className="border-t pt-2">
                    <MatchExplanation match={m.match} />
                  </div>
                </TalentCardView>
              </li>
            ))}
          </ul>
        )
      ) : cards.length === 0 ? (
        <Empty />
      ) : (
        <ul className="stagger grid gap-3">
          {cards.map((c) => (
            <li key={c.candidate_id}>
              <TalentCardView card={c} href={`/company/candidates/${c.candidate_id}${suffix}`} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Empty() {
  return (
    <Card>
      <CardContent className="py-10 text-center text-sm text-muted-foreground">
        No discoverable candidates match yet. Try fewer filters.
      </CardContent>
    </Card>
  );
}
