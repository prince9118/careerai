"use client";

import { SearchIcon } from "lucide-react";
import { useRouter } from "next/navigation";

import { nativeSelectClass } from "@/components/company-fields";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SENIORITY, WORK_MODES } from "@/lib/labels";

type Search = Record<string, string | string[] | undefined>;

export function TalentFilters({ initial, jobs }: { initial: Search; jobs: { id: string; title: string }[] }) {
  const router = useRouter();
  const get = (k: string) => (typeof initial[k] === "string" ? (initial[k] as string) : "");

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const params = new URLSearchParams();
    for (const [k, v] of new FormData(e.currentTarget).entries()) {
      const s = String(v).trim();
      if (s) params.set(k, s);
    }
    router.push(`/company/talent${params.size ? `?${params}` : ""}`);
  }

  return (
    <form onSubmit={onSubmit} role="search" className="grid gap-2">
      <div className="grid gap-2 sm:grid-cols-[1fr_16rem]">
        <div className="relative">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            name="q"
            aria-label="Describe who you're looking for"
            placeholder="e.g. backend engineer who has scaled Postgres"
            defaultValue={get("q")}
            className="pl-8"
          />
        </div>
        <select name="job" aria-label="Rank for job" defaultValue={get("job")} className={nativeSelectClass}>
          <option value="">Rank for a job…</option>
          {jobs.map((j) => (
            <option key={j.id} value={j.id}>
              {j.title}
            </option>
          ))}
        </select>
      </div>
      <div className="grid gap-2 sm:flex sm:flex-wrap">
        <Input
          name="skills"
          aria-label="Must-have skills"
          placeholder="Must-have skills, comma-separated"
          defaultValue={get("skills")}
          className="sm:min-w-64 sm:flex-1"
        />
        <Input
          name="min_years"
          aria-label="Minimum years"
          type="number"
          min={0}
          max={50}
          placeholder="Min. years"
          defaultValue={get("min_years")}
          className="sm:w-28"
        />
        <select
          name="seniority"
          aria-label="Seniority"
          defaultValue={get("seniority")}
          className={`${nativeSelectClass} sm:w-36`}
        >
          <option value="">Any level</option>
          {SENIORITY.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <select
          name="work_mode"
          aria-label="Work mode"
          defaultValue={get("work_mode")}
          className={`${nativeSelectClass} sm:w-36`}
        >
          <option value="">Any work mode</option>
          {WORK_MODES.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <Input
          name="country"
          aria-label="Country"
          placeholder="Country"
          maxLength={2}
          defaultValue={get("country")}
          className="sm:w-24"
        />
        <Button type="submit">Search</Button>
      </div>
    </form>
  );
}
