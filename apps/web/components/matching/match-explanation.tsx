"use client";

import { CheckIcon, ChevronDownIcon, MinusIcon } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import type { MatchOut } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const BAND_STYLE: Record<string, string> = {
  strong: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300",
  good: "bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-300",
  fair: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300",
  weak: "bg-muted text-muted-foreground",
  excluded: "bg-muted text-muted-foreground",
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
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium tabular-nums capitalize",
        BAND_STYLE[band] ?? BAND_STYLE.weak,
      )}
      title={`Match score ${Math.round(score * 100)} / 100`}
    >
      {Math.round(score * 100)}% · {band}
    </span>
  );
}

export function MatchExplanation({ match, defaultOpen = false }: { match: MatchOut; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  const components = Object.entries(match.components).sort(
    (a, b) => Number(b[1].weight ?? 0) - Number(a[1].weight ?? 0),
  );

  return (
    <div className="grid gap-3 text-sm">
      {match.highlights.length > 0 && (
        <ul className="grid gap-1">
          {match.highlights.map((h) => (
            <li key={h} className="flex items-start gap-2">
              <CheckIcon className="mt-0.5 size-3.5 shrink-0 text-emerald-600" aria-hidden />
              {h}
            </li>
          ))}
        </ul>
      )}
      {match.gaps.length > 0 && (
        <ul className="grid gap-1 text-muted-foreground">
          {match.gaps.map((g) => (
            <li key={g} className="flex items-start gap-2">
              <MinusIcon className="mt-0.5 size-3.5 shrink-0 text-amber-600" aria-hidden />
              {g}
            </li>
          ))}
        </ul>
      )}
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
