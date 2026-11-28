"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { REJECTION_REASONS, STAGES, StageBadge } from "@/components/applications/stage";
import { nativeSelectClass } from "@/components/company-fields";
import { MatchBadge } from "@/components/matching/match-explanation";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api/client";
import { useAction } from "@/lib/use-action";

type App = {
  id: string;
  job_title: string;
  candidate: { full_name: string; title?: string | null; total_years: number };
  stage: string;
  match_score?: number | null;
  applied_at: string;
};

const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });

function band(score: number): string {
  return score >= 0.75 ? "strong" : score >= 0.6 ? "good" : score >= 0.45 ? "fair" : "weak";
}

export function ApplicationsTable({ apps }: { apps: App[] }) {
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [target, setTarget] = useState("screening");
  const [reason, setReason] = useState("other");
  const { run, pending } = useAction();

  if (apps.length === 0) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-muted-foreground">
          No applications match.
        </CardContent>
      </Card>
    );
  }

  function toggle(id: string) {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  }

  async function bulkMove() {
    if (
      target === "rejected" &&
      !window.confirm(`Reject ${selected.size} applicant(s)? Each will be notified.`)
    )
      return;
    let summary = "";
    await run(async () => {
      const res = await api.POST("/api/v1/company/applications/bulk-transition", {
        body: {
          application_ids: [...selected],
          to_stage: target as never,
          reason_code: target === "rejected" ? (reason as never) : null,
        },
      });
      if (res.data) {
        summary = `${res.data.succeeded.length} moved${res.data.failed.length ? `, ${res.data.failed.length} skipped (not allowed from their stage)` : ""}`;
      }
      return res;
    });
    if (summary) toast.success(summary);
    setSelected(new Set());
  }

  return (
    <div className="grid gap-3">
      {selected.size > 0 && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-muted/40 p-2 text-sm">
          <span className="font-medium">{selected.size} selected</span>
          <select
            aria-label="Move to stage"
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            className={`${nativeSelectClass} w-40`}
          >
            {STAGES.filter((s) => s.value !== "withdrawn" && s.value !== "applied").map((s) => (
              <option key={s.value} value={s.value}>
                Move to {s.label}
              </option>
            ))}
          </select>
          {target === "rejected" && (
            <select
              aria-label="Rejection reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className={`${nativeSelectClass} w-40`}
            >
              {REJECTION_REASONS.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
          )}
          <Button size="sm" onClick={bulkMove} disabled={pending}>
            Apply
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())}>
            Clear
          </Button>
        </div>
      )}
      <Card>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-8">
                  <input
                    type="checkbox"
                    aria-label="Select all"
                    checked={selected.size === apps.length}
                    onChange={(e) =>
                      setSelected(e.target.checked ? new Set(apps.map((a) => a.id)) : new Set())
                    }
                    className="size-4 accent-primary"
                  />
                </TableHead>
                <TableHead>Candidate</TableHead>
                <TableHead className="hidden md:table-cell">Job</TableHead>
                <TableHead>Stage</TableHead>
                <TableHead>Match</TableHead>
                <TableHead className="hidden sm:table-cell">Applied</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {apps.map((a) => (
                <TableRow key={a.id}>
                  <TableCell>
                    <input
                      type="checkbox"
                      aria-label={`Select ${a.candidate.full_name}`}
                      checked={selected.has(a.id)}
                      onChange={() => toggle(a.id)}
                      className="size-4 accent-primary"
                    />
                  </TableCell>
                  <TableCell>
                    <Link
                      href={`/company/applications/${a.id}`}
                      className="font-medium underline-offset-4 hover:underline"
                    >
                      {a.candidate.full_name}
                    </Link>
                    <div className="text-xs text-muted-foreground">
                      {[a.candidate.title, `${a.candidate.total_years} yrs`].filter(Boolean).join(" · ")}
                    </div>
                  </TableCell>
                  <TableCell className="hidden md:table-cell">{a.job_title}</TableCell>
                  <TableCell>
                    <StageBadge stage={a.stage} />
                  </TableCell>
                  <TableCell>
                    {a.match_score != null && <MatchBadge score={a.match_score} band={band(a.match_score)} />}
                  </TableCell>
                  <TableCell className="hidden text-muted-foreground sm:table-cell">
                    {dateFmt.format(new Date(a.applied_at))}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
