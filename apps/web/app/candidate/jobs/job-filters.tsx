"use client";

import { SearchIcon } from "lucide-react";
import { useRouter } from "next/navigation";

import { nativeSelectClass } from "@/components/company-fields";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EMPLOYMENT_TYPES, SENIORITY, WORK_MODES } from "@/lib/labels";

type Search = Record<string, string | string[] | undefined>;

export function JobFilters({ initial }: { initial: Search }) {
  const router = useRouter();
  const get = (k: string) => (typeof initial[k] === "string" ? (initial[k] as string) : "");

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const params = new URLSearchParams();
    for (const [k, v] of new FormData(e.currentTarget).entries()) {
      const s = String(v).trim();
      if (s) params.set(k, s);
    }
    router.push(`/candidate/jobs${params.size ? `?${params}` : ""}`);
  }

  const select = (name: string, label: string, options: readonly { value: string; label: string }[]) => (
    <select
      name={name}
      aria-label={label}
      defaultValue={get(name)}
      className={`${nativeSelectClass} sm:w-36`}
    >
      <option value="">{label}</option>
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );

  return (
    <form onSubmit={onSubmit} role="search" className="grid gap-2 sm:flex sm:flex-wrap">
      <div className="relative sm:min-w-64 sm:flex-1">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          name="q"
          aria-label="Search jobs"
          placeholder="Title, skill or company"
          defaultValue={get("q")}
          className="pl-8"
        />
      </div>
      {select("work_mode", "Any work mode", WORK_MODES)}
      {select("employment_type", "Any type", EMPLOYMENT_TYPES)}
      {select("seniority", "Any level", SENIORITY)}
      <Input
        name="country"
        aria-label="Country code"
        placeholder="Country"
        defaultValue={get("country")}
        maxLength={2}
        className="sm:w-24"
      />
      <Button type="submit">Search</Button>
    </form>
  );
}
