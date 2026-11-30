import Link from "next/link";
import { ArrowRightIcon } from "lucide-react";

import { MatchBadge } from "@/components/matching/match-explanation";
import type { components } from "@/lib/api/schema";
import { serverApi } from "@/lib/api/server";
import { SENIORITY, labelOf } from "@/lib/labels";

type CandidateMatch = components["schemas"]["CandidateMatch"];
type Point = { text: string; source?: string; quote?: string };

/**
 * The shortlist for a job: anonymised candidates, each with why they fit, what to check and
 * why the role might appeal to them. Layout adapted, with the author's permission, from the
 * shortlist in anand9125/elip.yc.
 */
export async function TopMatches({ jobId }: { jobId: string }) {
  const { data: recs = [] } = await (
    await serverApi()
  ).GET("/api/v1/company/jobs/{job_id}/recommended-candidates", {
    params: { path: { job_id: jobId }, query: { limit: 6 } },
  });
  return (
    <section aria-labelledby="shortlist-title" className="grid gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="shortlist-title" className="text-2xl">
            Top matching candidates
          </h2>
          <p className="mt-1 max-w-prose text-sm text-muted-foreground">
            People are shown without their names or contact details. A shortlist is not confirmed interest:
            nobody on it knows about the role until you request contact.
          </p>
        </div>
        <Link
          href={`/company/talent?job=${jobId}`}
          className="group inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          See all
          <ArrowRightIcon className="size-3.5 transition-transform group-hover:translate-x-0.5" />
        </Link>
      </div>
      {recs.length === 0 ? (
        <p className="rounded-2xl border bg-card p-5 text-sm text-muted-foreground">
          No matching candidates yet. Confirm the role&apos;s requirements and publish it to widen the search.
        </p>
      ) : (
        <ul className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {recs.map((r) => (
            <ShortlistCard key={r.candidate.candidate_id} rec={r} jobId={jobId} />
          ))}
        </ul>
      )}
    </section>
  );
}

function ShortlistCard({ rec, jobId }: { rec: CandidateMatch; jobId: string }) {
  const { candidate: c, match } = rec;
  const d = (match.detail ?? {}) as Record<string, Point[]>;
  const meta = [
    c.seniority ? labelOf(SENIORITY, c.seniority) : null,
    `${c.total_years} yrs`,
    c.country,
  ].filter(Boolean);
  return (
    <li className="flex min-w-0 flex-col gap-4 rounded-3xl border bg-card p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold">{c.title ?? "Candidate"}</p>
          <p className="text-sm text-muted-foreground">{meta.join(" · ")}</p>
        </div>
        <MatchBadge score={match.score} band={match.band} />
      </div>
      {match.highlights[0] && <p className="text-sm">{match.highlights[0]}</p>}
      <Section title="Why they fit" points={d.fits ?? []} />
      <Section title="What to check" points={d.check ?? []} />
      <Section title="Why the role might appeal to them" points={d.appeal ?? []} />
      <Link
        href={`/company/candidates/${c.candidate_id}?job=${jobId}`}
        className="mt-auto inline-flex w-fit items-center gap-1 border-t pt-3 text-sm font-medium underline-offset-4 hover:underline"
      >
        {c.title ?? "View candidate"} <span className="sr-only">: view candidate</span>
        <ArrowRightIcon className="size-3.5" aria-hidden />
      </Link>
    </li>
  );
}

function Section({ title, points }: { title: string; points: Point[] }) {
  if (points.length === 0) return null;
  return (
    <div className="text-sm">
      <p className="mb-1.5 text-xs font-medium tracking-wide text-muted-foreground uppercase">{title}</p>
      <ul className="flex list-disc flex-col gap-1.5 pl-5">
        {points.map((p, i) => (
          <li key={i}>
            {p.text}
            {p.quote && (
              <span className="mt-0.5 block text-xs text-muted-foreground">
                From {p.source === "posting" ? "your role" : "their profile"}: “{p.quote}”
              </span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
