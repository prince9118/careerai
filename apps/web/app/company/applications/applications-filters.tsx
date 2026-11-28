"use client";

import { useRouter } from "next/navigation";

import { STAGES } from "@/components/applications/stage";
import { nativeSelectClass } from "@/components/company-fields";

type Search = Record<string, string | string[] | undefined>;

export function ApplicationsFilters({
  initial,
  jobs,
}: {
  initial: Search;
  jobs: { id: string; title: string }[];
}) {
  const router = useRouter();
  const get = (k: string) => (typeof initial[k] === "string" ? (initial[k] as string) : "");

  function update(key: string, value: string) {
    const params = new URLSearchParams();
    for (const k of ["job", "stage", "sort"]) {
      const v = k === key ? value : get(k);
      if (v) params.set(k, v);
    }
    router.push(`/company/applications${params.size ? `?${params}` : ""}`);
  }

  return (
    <div className="flex flex-wrap gap-2">
      <select
        aria-label="Job"
        value={get("job")}
        onChange={(e) => update("job", e.target.value)}
        className={`${nativeSelectClass} sm:w-64`}
      >
        <option value="">All jobs</option>
        {jobs.map((j) => (
          <option key={j.id} value={j.id}>
            {j.title}
          </option>
        ))}
      </select>
      <select
        aria-label="Stage"
        value={get("stage")}
        onChange={(e) => update("stage", e.target.value)}
        className={`${nativeSelectClass} sm:w-40`}
      >
        <option value="">All stages</option>
        {STAGES.map((s) => (
          <option key={s.value} value={s.value}>
            {s.label}
          </option>
        ))}
      </select>
      <select
        aria-label="Sort"
        value={get("sort") || "recent"}
        onChange={(e) => update("sort", e.target.value)}
        className={`${nativeSelectClass} sm:w-40`}
      >
        <option value="recent">Newest first</option>
        <option value="match">Best match</option>
      </select>
    </div>
  );
}
