import { BriefcaseIcon, MapPinIcon, WalletIcon } from "lucide-react";

import { EMPLOYMENT_TYPES, SENIORITY, WORK_MODES, labelOf } from "@/lib/labels";

type Salary = { min?: number | null; max?: number | null; currency: string; period: string } | null;

export function formatSalary(s: Salary | undefined): string | null {
  if (!s || (s.min == null && s.max == null)) return null;
  const fmt = new Intl.NumberFormat(undefined, {
    style: "currency",
    currency: s.currency,
    maximumFractionDigits: 0,
    notation: "compact",
  });
  const range =
    s.min != null && s.max != null
      ? `${fmt.format(s.min)}–${fmt.format(s.max)}`
      : s.min != null
        ? `from ${fmt.format(s.min)}`
        : `up to ${fmt.format(s.max!)}`;
  return `${range} / ${s.period === "year" ? "yr" : s.period === "month" ? "mo" : "hr"}`;
}

export function formatLocation(city?: string | null, country?: string | null, mode?: string): string {
  const place = [city, country].filter(Boolean).join(", ");
  const m = labelOf(WORK_MODES, mode);
  return place ? `${place} · ${m}` : m;
}

export function JobMeta({
  workMode,
  employmentType,
  seniority,
  city,
  country,
  salary,
}: {
  workMode: string;
  employmentType: string;
  seniority?: string | null;
  city?: string | null;
  country?: string | null;
  salary?: Salary;
}) {
  const pay = formatSalary(salary);
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
      <span className="inline-flex items-center gap-1">
        <MapPinIcon className="size-3.5" /> {formatLocation(city, country, workMode)}
      </span>
      <span className="inline-flex items-center gap-1">
        <BriefcaseIcon className="size-3.5" /> {labelOf(EMPLOYMENT_TYPES, employmentType)}
        {seniority ? ` · ${labelOf(SENIORITY, seniority)}` : ""}
      </span>
      {pay && (
        <span className="inline-flex items-center gap-1">
          <WalletIcon className="size-3.5" /> {pay}
        </span>
      )}
    </div>
  );
}
