export const SENIORITY = [
  { value: "intern", label: "Intern" },
  { value: "junior", label: "Junior" },
  { value: "mid", label: "Mid-level" },
  { value: "senior", label: "Senior" },
  { value: "lead", label: "Lead" },
  { value: "principal", label: "Principal" },
  { value: "executive", label: "Executive" },
] as const;

export const WORK_MODES = [
  { value: "remote", label: "Remote" },
  { value: "hybrid", label: "Hybrid" },
  { value: "onsite", label: "On-site" },
] as const;

export const EMPLOYMENT_TYPES = [
  { value: "full_time", label: "Full-time" },
  { value: "part_time", label: "Part-time" },
  { value: "contract", label: "Contract" },
  { value: "internship", label: "Internship" },
  { value: "temporary", label: "Temporary" },
] as const;

export const PROFICIENCY = [
  { value: "", label: "Level…" },
  { value: "beginner", label: "Beginner" },
  { value: "intermediate", label: "Intermediate" },
  { value: "advanced", label: "Advanced" },
  { value: "expert", label: "Expert" },
] as const;

export const DEALBREAKERS = [
  { value: "work_modes", label: "Work mode" },
  { value: "min_salary", label: "Minimum salary" },
  { value: "employment_types", label: "Employment type" },
  { value: "industries_exclude", label: "Excluded industries" },
  { value: "preferred_locations", label: "Location" },
] as const;

export const COMPLETENESS_LABELS: Record<string, string> = {
  headline: "Add a headline",
  summary: "Write a short summary",
  location: "Add your location",
  experience: "Add work experience",
  education: "Add education",
  skills: "List at least 3 skills",
  preferences: "Set job preferences",
  resume: "Upload a resume",
};

export function labelOf(list: readonly { value: string; label: string }[], value: string | null | undefined) {
  return list.find((x) => x.value === value)?.label ?? value ?? "";
}

const monthFmt = new Intl.DateTimeFormat(undefined, { month: "short", year: "numeric" });

export function formatPeriod(
  start: string | null | undefined,
  end: string | null | undefined,
  current = false,
) {
  const s = start ? monthFmt.format(new Date(start)) : "";
  const e = current ? "Present" : end ? monthFmt.format(new Date(end)) : "";
  return [s, e].filter(Boolean).join(" – ");
}
