"use client";

import { CheckIcon, ChevronDownIcon, MinusIcon } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import type { MatchOut } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const BAND_STYLE: Record<string, string> = {
  strong: "border border-foreground bg-foreground text-background",
  good: "border border-foreground/30 text-foreground",
  fair: "border border-transparent bg-secondary text-secondary-foreground",
  weak: "border border-transparent bg-secondary text-muted-foreground",
  excluded: "border border-transparent bg-secondary text-muted-foreground",
};

/** The band in plain words: strong fit, fit, or a stretch. */
export const FIT_LABEL: Record<string, string> = {
  strong: "Strong fit",
  good: "Fit",
  fair: "Stretch",
  weak: "Stretch",
  excluded: "Set aside",
};

const COMPONENT_LABELS: Record<string, string> = {
  skills: "Skills",
  experience: "Experience",
  role: "Role & seniority",
  semantic: "Overall profile fit",
  location: "Location & work mode",
  preferences: "Preferences",
};

export function MatchBadge({ score, band }: { score: number; band: string }) {
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap tabular-nums",
        BAND_STYLE[band] ?? BAND_STYLE.weak,
      )}
      title={`Match score ${Math.round(score * 100)} / 100`}
    >
      {Math.round(score * 100)}% · {FIT_LABEL[band] ?? band}
    </span>
  );
}

export function MatchExplanation({ match, defaultOpen = false }: { match: MatchOut; defaultOpen?: boolean }) {
  return (
    <div className="grid gap-3 text-sm">
      {match.highlights.length > 0 && (
        <ul className="grid gap-1">
          {match.highlights.map((h) => (
            <li key={h} className="flex items-start gap-2">
              <CheckIcon className="mt-0.5 size-3.5 shrink-0 text-success" aria-hidden />
              {h}
            </li>
          ))}
        </ul>
      )}
      {match.gaps.length > 0 && (
        <ul className="grid gap-1 text-muted-foreground">
          {match.gaps.map((g) => (
            <li key={g} className="flex items-start gap-2">
              <MinusIcon className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden />
              {g}
            </li>
          ))}
        </ul>
      )}
      <ScoreBreakdown match={match} defaultOpen={defaultOpen} />
    </div>
  );
}

/** How the score was built: each component, its weight and value. */
export function ScoreBreakdown({ match, defaultOpen = false }: { match: MatchOut; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  const components = Object.entries(match.components).sort(
    (a, b) => Number(b[1].weight ?? 0) - Number(a[1].weight ?? 0),
  );
  return (
    <div className="grid gap-3">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="inline-flex w-fit items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
      >
        <ChevronDownIcon className={cn("size-3.5 transition-transform", open && "rotate-180")} />
        {open ? "Hide" : "Show"} score breakdown
      </button>
      {open && (
        <dl className="grid gap-2">
          {components.map(([key, c]) => {
            const value = Number(c.score ?? 0);
            return (
              <div key={key} className="grid grid-cols-[9rem_1fr_3rem] items-center gap-3">
                <dt className="text-xs">
                  {COMPONENT_LABELS[key] ?? key}{" "}
                  <span className="text-muted-foreground">×{Number(c.weight ?? 0).toFixed(2)}</span>
                </dt>
                <dd className="h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden>
                  <div
                    className="h-full origin-left animate-grow rounded-full bg-brand"
                    style={{ width: `${Math.round(value * 100)}%` }}
                  />
                </dd>
                <dd className="text-right text-xs tabular-nums">{Math.round(value * 100)}</dd>
              </div>
            );
          })}
          <p className="text-xs text-muted-foreground">
            Scores are computed from your profile data by a deterministic engine ({match.ranking_version}); AI
            is never asked to judge a match.
          </p>
        </dl>
      )}
    </div>
  );
}

export function SkillChips({
  skills,
  variant = "secondary",
}: {
  skills: string[];
  variant?: "secondary" | "outline";
}) {
  return (
    <div className="flex flex-wrap gap-1">
      {skills.map((s) => (
        <Badge key={s} variant={variant}>
          {s}
        </Badge>
      ))}
    </div>
  );
}
