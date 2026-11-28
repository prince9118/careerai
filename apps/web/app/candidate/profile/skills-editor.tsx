"use client";

import { XIcon } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import type { CandidateSkillOut, SkillIn } from "@/lib/api/types";
import { PROFICIENCY } from "@/lib/labels";
import { useAction } from "@/lib/use-action";
import { cn } from "@/lib/utils";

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
  const [source, setSource] = useState(initial);
  const { run, pending } = useAction();

  // After a save, the server re-renders with normalised skills: adopt them.
  if (source !== initial) {
    setSource(initial);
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

function SkillSearch({ onPick }: { onPick: (name: string) => void }) {
  const [q, setQ] = useState("");
  const [options, setOptions] = useState<{ id: number; name: string; category: string }[]>([]);
  const [active, setActive] = useState(-1);
  const listId = useId();
  const seq = useRef(0);

  useEffect(() => {
    const term = q.trim();
    if (!term) return;
    const mine = ++seq.current;
    const t = setTimeout(async () => {
      const { data } = await api.GET("/api/v1/skills", { params: { query: { q: term, limit: 8 } } });
      if (mine === seq.current) {
        setOptions(data ?? []);
        setActive(-1);
      }
    }, 150);
    return () => clearTimeout(t);
  }, [q]);

  function pick(name: string) {
    onPick(name);
    setQ("");
    setOptions([]);
  }

  return (
    <div className="relative max-w-md">
      <Input
        role="combobox"
        aria-label="Add a skill"
        aria-expanded={options.length > 0}
        aria-controls={listId}
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        placeholder="Add a skill, e.g. Python"
        value={q}
        onChange={(e) => {
          setQ(e.target.value);
          if (!e.target.value.trim()) setOptions([]);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((a) => Math.min(a + 1, options.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, -1));
          } else if (e.key === "Enter") {
            e.preventDefault();
            pick(active >= 0 ? options[active]!.name : q);
          } else if (e.key === "Escape") {
            setOptions([]);
          }
        }}
      />
      {options.length > 0 && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 w-full overflow-hidden rounded-lg border bg-popover shadow-md"
        >
          {options.map((o, i) => (
            <li
              key={o.id}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(o.name);
              }}
              className={cn(
                "flex cursor-pointer justify-between px-3 py-1.5 text-sm",
                i === active ? "bg-muted" : "hover:bg-muted",
              )}
            >
              <span>{o.name}</span>
              <span className="text-xs text-muted-foreground capitalize">{o.category}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
