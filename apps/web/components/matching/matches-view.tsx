"use client";

import { BanIcon, ChevronDownIcon, CircleHelpIcon, ExternalLinkIcon, WandSparklesIcon } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { SaveJobButton } from "@/components/jobs/save-job-button";
import { MatchBadge, ScoreBreakdown } from "@/components/matching/match-explanation";
import { buttonVariants } from "@/components/ui/button";
import type { components } from "@/lib/api/schema";
import { cn } from "@/lib/utils";

import { DismissButton } from "@/app/candidate/recommendations/dismiss-button";

type Recommendation = components["schemas"]["Recommendation"];
type Point = { text: string; source?: string; quote?: string };
type Fit = "all" | "strong" | "good" | "stretch";

const fitOf = (band: string): Exclude<Fit, "all"> =>
  band === "strong" ? "strong" : band === "good" ? "good" : "stretch";

/**
 * Matches and what was set aside. Adapted, with the author's permission, from the matches
 * view in anand9125/elip.yc: tabs, fit filters, and cards that open to show why a job fits,
 * what might be missing and what to check, each point with its evidence.
 */
export function MatchesView({
  matches,
  setAside,
}: {
  matches: Recommendation[];
  setAside: Recommendation[];
}) {
  const [tab, setTab] = useState<"matches" | "aside">("matches");
  const [fit, setFit] = useState<Fit>("all");
  const [allOpen, setAllOpen] = useState<boolean | null>(null);
  const shown = fit === "all" ? matches : matches.filter((m) => fitOf(m.match.band) === fit);
  const count = (f: Fit) =>
    f === "all" ? matches.length : matches.filter((m) => fitOf(m.match.band) === f).length;

  return (
    <div className="flex flex-col gap-6">
      <div
        role="tablist"
        aria-label="Matches"
        className="inline-flex w-fit gap-1 rounded-lg bg-secondary p-1"
      >
        <Tab active={tab === "matches"} onClick={() => setTab("matches")}>
          Matches ({matches.length})
        </Tab>
        <Tab active={tab === "aside"} onClick={() => setTab("aside")}>
          Set aside ({setAside.length})
        </Tab>
      </div>

      {tab === "matches" ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div role="group" aria-label="Filter by fit" className="flex flex-wrap gap-2">
              {(["all", "strong", "good", "stretch"] as const).map((f) => (
                <button
                  key={f}
                  type="button"
                  aria-pressed={fit === f}
                  onClick={() => setFit(f)}
                  className={cn(
                    "inline-flex h-9 items-center gap-1.5 rounded-full border px-4 text-sm transition-colors",
                    fit === f
                      ? "border-foreground bg-foreground text-background"
                      : "border-foreground/15 bg-card hover:border-foreground/30",
                  )}
                >
                  {f === "all" ? "All" : f === "strong" ? "Strong fit" : f === "good" ? "Fit" : "Stretch"}
                  <span className="tabular-nums opacity-80">{count(f)}</span>
                </button>
              ))}
            </div>
            {shown.length > 1 && (
              <button
                type="button"
                onClick={() => setAllOpen(!(allOpen ?? false))}
                className="text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
              >
                {allOpen ? "Collapse all" : "Expand all"}
              </button>
            )}
          </div>
          {shown.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              {matches.length === 0
                ? "No matches yet. Add skills and preferences, and new roles will appear here."
                : "No matches with this label."}
            </p>
          ) : (
            <ol className="flex flex-col gap-3" aria-label="Matches">
              {shown.map((r, i) => (
                <MatchCard key={`${r.job.id}-${String(allOpen)}`} rec={r} defaultOpen={allOpen ?? i === 0} />
              ))}
            </ol>
          )}
        </>
      ) : (
        <SetAside items={setAside} />
      )}
    </div>
  );
}

function Tab({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      onClick={onClick}
      className={cn(
        "rounded-md px-3 py-1.5 text-sm transition-colors",
        active
          ? "bg-card font-medium text-foreground shadow-sm"
          : "text-muted-foreground hover:text-foreground",
      )}
    >
      {children}
    </button>
  );
}

function Cited({ point }: { point: Point }) {
  return (
    <li>
      {point.text}
      {point.quote && (
        <span className="mt-0.5 block text-xs text-muted-foreground">
          From {point.source === "posting" ? "the job posting" : "your profile"}: “{point.quote}”
        </span>
      )}
    </li>
  );
}

function Column({ title, icon, points }: { title: string; icon?: React.ReactNode; points: Point[] }) {
  if (points.length === 0) return null;
  return (
    <section>
      <h3 className="mb-1.5 flex items-center gap-1 font-sans text-sm font-medium tracking-normal">
        {icon} {title}
      </h3>
      <ul className="flex list-disc flex-col gap-1.5 pl-5">
        {points.map((p, i) => (
          <Cited key={i} point={p} />
        ))}
      </ul>
    </section>
  );
}

/** "Expand all" remounts the cards (their key changes), so each starts from the new default. */
function MatchCard({ rec, defaultOpen }: { rec: Recommendation; defaultOpen: boolean }) {
  const { job, match } = rec;
  const [open, setOpen] = useState(defaultOpen);
  const id = useId();
  const d = (match.detail ?? {}) as Record<string, Point[]>;
  const place = [job.location_city, job.location_country].filter(Boolean).join(", ");
  const summary = match.highlights[0] ?? "";

  return (
    <li className="flex flex-col rounded-2xl border bg-card" data-open={open ? "true" : "false"}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="flex w-full items-start gap-3 rounded-2xl p-4 text-left hover:bg-secondary/40 sm:p-5"
      >
        <span className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="text-sm text-muted-foreground">{job.company.name}</span>
            <MatchBadge score={match.score} band={match.band} />
          </span>
          <span className="text-base font-semibold">{job.title}</span>
          <span className="text-sm text-muted-foreground">
            {[
              place || null,
              job.work_mode === "onsite"
                ? "On-site"
                : job.work_mode[0]!.toUpperCase() + job.work_mode.slice(1),
            ]
              .filter(Boolean)
              .join(" · ")}
          </span>
          {summary && <span className="mt-1 text-sm">{summary}</span>}
        </span>
        <ChevronDownIcon
          aria-hidden
          className={cn(
            "mt-1 size-4 shrink-0 text-muted-foreground transition-transform",
            open && "rotate-180",
          )}
        />
        <span className="sr-only">{open ? "Hide details" : "Show details"}</span>
      </button>

      <div id={id} hidden={!open} className="flex flex-col gap-4 border-t px-4 pt-4 pb-4 sm:px-5">
        <div className="grid gap-5 text-sm md:grid-cols-3">
          <Column title="Why it fits" points={d.fits ?? []} />
          <Column title="What might be missing" points={d.missing ?? []} />
          <Column
            title="Check before you apply"
            icon={<CircleHelpIcon className="size-3.5" aria-hidden />}
            points={d.check ?? []}
          />
        </div>
        <ScoreBreakdown match={match} />
        <div className="flex flex-wrap items-center gap-2 border-t pt-3">
          <Link href={`/candidate/jobs/${job.id}`} className={buttonVariants({ size: "sm" })}>
            <ExternalLinkIcon /> View job
          </Link>
          <Link
            href={`/candidate/jobs/${job.id}#writing`}
            className={buttonVariants({ size: "sm", variant: "outline" })}
          >
            <WandSparklesIcon /> Tailor my resume
          </Link>
          <SaveJobButton jobId={job.id} saved={job.saved ?? false} />
          <DismissButton jobId={job.id} />
        </div>
      </div>
    </li>
  );
}

function SetAside({ items }: { items: Recommendation[] }) {
  if (items.length === 0) {
    return <p className="py-8 text-center text-sm text-muted-foreground">Nothing was set aside.</p>;
  }
  const groups = new Map<string, Recommendation[]>();
  for (const r of items) {
    const rule = (r.match.gated ?? "other").replace("dealbreaker:", "");
    groups.set(rule, [...(groups.get(rule) ?? []), r]);
  }
  const title: Record<string, string> = {
    work_mode: "Work mode",
    salary: "Pay",
    employment_type: "Employment type",
    industry: "Industry",
    location: "Location",
  };
  return (
    <div className="flex flex-col gap-6">
      <p className="text-sm text-muted-foreground">
        These roles break one of your rules, so they never appear in your matches. Change a rule in{" "}
        <Link href="/candidate/profile" className="text-foreground underline underline-offset-4">
          your preferences
        </Link>{" "}
        to bring them back.
      </p>
      {[...groups.entries()].map(([rule, rs]) => (
        <section key={rule} className="flex flex-col gap-2" aria-label={`Set aside: ${title[rule] ?? rule}`}>
          <h3 className="flex items-center gap-2 font-sans text-sm font-semibold tracking-normal">
            <BanIcon className="size-4 text-destructive" aria-hidden /> {title[rule] ?? rule}{" "}
            <span className="font-normal text-muted-foreground">({rs.length})</span>
          </h3>
          <ul className="flex flex-col divide-y rounded-2xl border bg-card">
            {rs.map((r) => (
              <li
                key={r.job.id}
                className="flex flex-col gap-1 p-3 text-sm sm:flex-row sm:items-baseline sm:gap-4"
              >
                <div className="min-w-0 flex-1">
                  <Link href={`/candidate/jobs/${r.job.id}`} className="font-medium hover:underline">
                    {r.job.title}
                  </Link>{" "}
                  <span className="text-muted-foreground">at {r.job.company.name}</span>
                </div>
                <div className="text-muted-foreground sm:max-w-[55%] sm:text-right">
                  {r.match.gated_reason}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
