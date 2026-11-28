import Link from "next/link";

import { MatchBadge } from "@/components/matching/match-explanation";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { serverApi } from "@/lib/api/server";

export async function TopMatches({ jobId, rerank = false }: { jobId: string; rerank?: boolean }) {
  const { data: recs = [] } = await (
    await serverApi()
  ).GET("/api/v1/company/jobs/{job_id}/recommended-candidates", {
    params: { path: { job_id: jobId }, query: { limit: 5, rerank } },
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle>Top matching candidates</CardTitle>
        <CardDescription>
          {rerank
            ? "Engine shortlist re-ranked by AI (candidates who allow AI processing)."
            : "Discoverable candidates ranked for this job's confirmed requirements."}
        </CardDescription>
        <CardAction className="flex gap-2">
          <Link
            href={rerank ? `/company/jobs/${jobId}` : `/company/jobs/${jobId}?rank=ai`}
            scroll={false}
            className={buttonVariants({ variant: "ghost", size: "sm" })}
          >
            {rerank ? "Standard ranking" : "AI re-rank"}
          </Link>
          <Link
            href={`/company/talent?job=${jobId}`}
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            See all
          </Link>
        </CardAction>
      </CardHeader>
      <CardContent>
        {recs.length === 0 ? (
          <p className="text-sm text-muted-foreground">No matching candidates yet.</p>
        ) : (
          <ul className="divide-y">
            {recs.map((r) => (
              <li key={r.candidate.candidate_id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
                <Link
                  href={`/company/candidates/${r.candidate.candidate_id}?job=${jobId}`}
                  className="min-w-0 flex-1 font-medium underline-offset-4 hover:underline"
                >
                  {r.candidate.title ?? "Candidate"} · {r.candidate.total_years} yrs
                </Link>
                <span className="hidden text-muted-foreground sm:inline">
                  {(r.match.rerank?.reason as string | undefined) ?? r.match.highlights[0]}
                </span>
                <MatchBadge score={r.match.score} band={r.match.band} />
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
