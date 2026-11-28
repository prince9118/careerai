"use client";

import { useRouter } from "next/navigation";

import { nativeSelectClass } from "@/components/company-fields";

export function FunnelJobFilter({ jobs, value }: { jobs: { id: string; title: string }[]; value: string }) {
  const router = useRouter();
  return (
    <select
      aria-label="Filter funnel by job"
      value={value}
      onChange={(e) =>
        router.push(e.target.value ? `/company/analytics?job=${e.target.value}` : "/company/analytics")
      }
      className={`${nativeSelectClass} sm:w-72`}
    >
      <option value="">All jobs</option>
      {jobs.map((j) => (
        <option key={j.id} value={j.id}>
          {j.title}
        </option>
      ))}
    </select>
  );
}
