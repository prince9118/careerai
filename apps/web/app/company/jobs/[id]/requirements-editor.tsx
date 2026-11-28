"use client";

import { CheckCircle2Icon, XIcon } from "lucide-react";
import { useState } from "react";

import { SkillSearch } from "@/components/skill-search";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import type { CompanyJobOut, RequirementIn } from "@/lib/api/types";
import { useAction } from "@/lib/use-action";

type Row = { name: string; importance: "required" | "preferred"; min_years: string };

function toRows(job: CompanyJobOut): Row[] {
  return job.requirements.map((r) => ({
    name: r.name,
    importance: r.importance,
    min_years: r.min_years?.toString() ?? "",
  }));
}

const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function RequirementsEditor({ job }: { job: CompanyJobOut }) {
  const [rows, setRows] = useState<Row[]>(() => toRows(job));
  const [source, setSource] = useState(job);
  const { run, pending } = useAction();
  if (source !== job) {
    setSource(job);
    setRows(toRows(job));
  }
  const archived = job.status === "archived";

  function add(name: string) {
    const clean = name.trim();
    if (!clean || rows.some((r) => r.name.toLowerCase() === clean.toLowerCase())) return;
    setRows([...rows, { name: clean, importance: "required", min_years: "" }]);
  }

  async function confirm() {
    const skills: RequirementIn[] = rows.map((r) => ({
      name: r.name,
      importance: r.importance,
      min_years: r.min_years === "" ? null : Number(r.min_years),
    }));
    await run(
      () =>
        api.PUT("/api/v1/company/jobs/{job_id}/requirements", {
          params: { path: { job_id: job.id } },
          body: { skills },
        }),
      { success: "Requirements confirmed" },
    );
  }

  return (
    <div className="grid gap-4">
      {job.requirements_confirmed_at ? (
        <p className="flex items-center gap-1.5 text-sm text-emerald-700 dark:text-emerald-400">
          <CheckCircle2Icon className="size-4" /> Confirmed{" "}
          {dateFmt.format(new Date(job.requirements_confirmed_at))}
        </p>
      ) : (
        <p className="text-sm text-amber-700 dark:text-amber-400">
          Not confirmed yet. Add at least one required skill and confirm to publish.
        </p>
      )}
      {!archived && <SkillSearch onPick={add} />}
      {rows.length > 0 && (
        <ul className="grid gap-2">
          {rows.map((row, i) => (
            <li key={row.name} className="flex flex-wrap items-center gap-2">
              <span className="min-w-40 flex-1 font-medium">{row.name}</span>
              <select
                aria-label={`Importance of ${row.name}`}
                className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
                value={row.importance}
                disabled={archived}
                onChange={(e) =>
                  setRows(
                    rows.map((r, j) =>
                      j === i ? { ...r, importance: e.target.value as Row["importance"] } : r,
                    ),
                  )
                }
              >
                <option value="required">Required</option>
                <option value="preferred">Preferred</option>
              </select>
              <Input
                aria-label={`Minimum years of ${row.name}`}
                type="number"
                min={0}
                max={50}
                step={0.5}
                placeholder="Min. years"
                className="w-28"
                value={row.min_years}
                disabled={archived}
                onChange={(e) =>
                  setRows(rows.map((r, j) => (j === i ? { ...r, min_years: e.target.value } : r)))
                }
              />
              {!archived && (
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Remove ${row.name}`}
                  onClick={() => setRows(rows.filter((_, j) => j !== i))}
                >
                  <XIcon />
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {!archived && (
        <Button onClick={confirm} disabled={pending || rows.length === 0} className="w-fit">
          {pending ? "Saving…" : "Confirm requirements"}
        </Button>
      )}
    </div>
  );
}
