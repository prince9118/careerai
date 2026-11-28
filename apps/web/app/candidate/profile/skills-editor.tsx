"use client";

import { XIcon } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import type { CandidateSkillOut, SkillIn } from "@/lib/api/types";
import { PROFICIENCY } from "@/lib/labels";
import { SkillSearch } from "@/components/skill-search";
import { useAction } from "@/lib/use-action";

type Row = { name: string; years: string; proficiency: string; verified: boolean };

function toRows(skills: CandidateSkillOut[]): Row[] {
  return skills.map((s) => ({
    name: s.name,
    years: s.years?.toString() ?? "",
    proficiency: s.proficiency ?? "",
    verified: s.is_verified,
  }));
}

export function SkillsEditor({ initial }: { initial: CandidateSkillOut[] }) {
  const [rows, setRows] = useState<Row[]>(() => toRows(initial));
  const [dirty, setDirty] = useState(false);
  const [source, setSource] = useState(() => JSON.stringify(initial));
  const { run, pending } = useAction();

  // After a save, the server re-renders with normalised skills: adopt them.
  if (source !== JSON.stringify(initial)) {
    setSource(JSON.stringify(initial));
    setRows(toRows(initial));
    setDirty(false);
  }

  function update(next: Row[]) {
    setRows(next);
    setDirty(true);
  }

  function add(name: string) {
    const clean = name.trim();
    if (!clean || rows.some((r) => r.name.toLowerCase() === clean.toLowerCase())) return;
    update([...rows, { name: clean, years: "", proficiency: "", verified: true }]);
  }

  async function save() {
    const body: SkillIn[] = rows.map((r) => ({
      name: r.name,
      years: r.years === "" ? null : Number(r.years),
      proficiency: (r.proficiency || null) as SkillIn["proficiency"],
    }));
    await run(() => api.PUT("/api/v1/candidates/me/skills", { body }), { success: "Skills saved" });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Skills</CardTitle>
        <CardDescription>
          Skills are matched to a shared taxonomy, so &ldquo;Postgres&rdquo; and &ldquo;PostgreSQL&rdquo;
          count as the same skill.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        <SkillSearch onPick={add} />
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">No skills yet.</p>
        ) : (
          <ul className="grid gap-2">
            {rows.map((row, i) => (
              <li key={row.name} className="flex flex-wrap items-center gap-2">
                <span className="min-w-40 flex-1 font-medium">
                  {row.name}{" "}
                  {!row.verified && (
                    <Badge variant="outline" title="Not in the curated taxonomy yet">
                      custom
                    </Badge>
                  )}
                </span>
                <Input
                  aria-label={`Years of ${row.name}`}
                  type="number"
                  min={0}
                  max={50}
                  step={0.5}
                  placeholder="Years"
                  className="w-24"
                  value={row.years}
                  onChange={(e) =>
                    update(rows.map((r, j) => (j === i ? { ...r, years: e.target.value } : r)))
                  }
                />
                <select
                  aria-label={`Level of ${row.name}`}
                  className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
                  value={row.proficiency}
                  onChange={(e) =>
                    update(rows.map((r, j) => (j === i ? { ...r, proficiency: e.target.value } : r)))
                  }
                >
                  {PROFICIENCY.map((p) => (
                    <option key={p.value} value={p.value}>
                      {p.label}
                    </option>
                  ))}
                </select>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Remove ${row.name}`}
                  onClick={() => update(rows.filter((_, j) => j !== i))}
                >
                  <XIcon />
                </Button>
              </li>
            ))}
          </ul>
        )}
        <Button onClick={save} disabled={pending || !dirty} className="w-fit">
          {pending ? "Saving…" : "Save skills"}
        </Button>
      </CardContent>
    </Card>
  );
}
