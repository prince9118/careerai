"use client";

import { useState } from "react";

import { CheckboxGroup, SelectField, splitList } from "@/components/controls";
import { Field } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/client";
import type { Preferences } from "@/lib/api/types";
import { DEALBREAKERS, EMPLOYMENT_TYPES, WORK_MODES } from "@/lib/labels";
import { useAction } from "@/lib/use-action";

type WorkMode = NonNullable<Preferences["work_modes"]>[number];
type EmploymentType = NonNullable<Preferences["employment_types"]>[number];
type Dealbreaker = NonNullable<Preferences["dealbreakers"]>[number];

function formatLocations(locs: Preferences["preferred_locations"] = []): string {
  return locs.map((l) => (l.city ? `${l.city} ${l.country}` : l.country)).join(", ");
}

/** "Berlin DE, US" -> [{city: "Berlin", country: "DE"}, {country: "US"}] */
function parseLocations(value: FormDataEntryValue | null): NonNullable<Preferences["preferred_locations"]> {
  return splitList(value).map((item) => {
    const parts = item.split(/\s+/);
    const last = parts[parts.length - 1]!;
    if (/^[A-Za-z]{2}$/.test(last)) {
      const city = parts.slice(0, -1).join(" ");
      return { city: city || null, country: last.toUpperCase() };
    }
    return { city: item, country: "US" };
  });
}

export function PreferencesForm({ initial }: { initial: Preferences }) {
  const { run, pending } = useAction();
  const [workModes, setWorkModes] = useState<WorkMode[]>(initial.work_modes ?? []);
  const [employment, setEmployment] = useState<EmploymentType[]>(initial.employment_types ?? []);
  const [dealbreakers, setDealbreakers] = useState<Dealbreaker[]>(initial.dealbreakers ?? []);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const salary = String(f.get("min_salary") ?? "").trim();
    const body: Preferences = {
      desired_titles: splitList(f.get("desired_titles")),
      work_modes: workModes,
      preferred_locations: parseLocations(f.get("preferred_locations")),
      willing_to_relocate: f.get("willing_to_relocate") === "on",
      min_salary: salary ? Number(salary) : null,
      salary_currency: String(f.get("salary_currency") || "USD").toUpperCase(),
      salary_period: f.get("salary_period") as Preferences["salary_period"],
      employment_types: employment,
      industries_include: splitList(f.get("industries_include")),
      industries_exclude: splitList(f.get("industries_exclude")),
      dealbreakers,
    };
    await run(() => api.PUT("/api/v1/candidates/me/preferences", { body }), { success: "Preferences saved" });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Job preferences</CardTitle>
        <CardDescription>
          Used to rank jobs for you. Anything marked as a dealbreaker is a hard filter in both directions:
          companies won&apos;t see you for jobs that break it.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="grid gap-5">
          <Field
            label="Desired titles"
            name="desired_titles"
            defaultValue={(initial.desired_titles ?? []).join(", ")}
            placeholder="Backend Engineer, Platform Engineer"
            hint="Comma-separated."
          />
          <CheckboxGroup
            legend="Work mode"
            name="work_modes"
            options={[...WORK_MODES]}
            value={workModes}
            onChange={setWorkModes}
          />
          <div className="grid gap-4 sm:grid-cols-[1fr_auto] sm:items-end">
            <Field
              label="Preferred locations"
              name="preferred_locations"
              defaultValue={formatLocations(initial.preferred_locations)}
              placeholder="Berlin DE, London GB"
              hint="City and two-letter country code, comma-separated."
            />
            <label className="flex items-center gap-2 pb-6 text-sm">
              <input
                type="checkbox"
                name="willing_to_relocate"
                defaultChecked={initial.willing_to_relocate}
                className="size-4 accent-primary"
              />
              Open to relocating
            </label>
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field
              label="Minimum salary"
              name="min_salary"
              type="number"
              min={0}
              step={1000}
              defaultValue={initial.min_salary ?? ""}
            />
            <Field
              label="Currency"
              name="salary_currency"
              defaultValue={initial.salary_currency}
              maxLength={3}
            />
            <SelectField
              label="Per"
              name="salary_period"
              defaultValue={initial.salary_period}
              options={[
                { value: "year", label: "Year" },
                { value: "month", label: "Month" },
                { value: "hour", label: "Hour" },
              ]}
            />
          </div>
          <CheckboxGroup
            legend="Employment type"
            name="employment_types"
            options={[...EMPLOYMENT_TYPES]}
            value={employment}
            onChange={setEmployment}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label="Industries I'd like"
              name="industries_include"
              defaultValue={(initial.industries_include ?? []).join(", ")}
              placeholder="Fintech, Healthcare"
            />
            <Field
              label="Industries to avoid"
              name="industries_exclude"
              defaultValue={(initial.industries_exclude ?? []).join(", ")}
              placeholder="Gambling"
            />
          </div>
          <CheckboxGroup
            legend="Dealbreakers (hard filters)"
            name="dealbreakers"
            options={[...DEALBREAKERS]}
            value={dealbreakers}
            onChange={setDealbreakers}
          />
          <Button type="submit" disabled={pending} className="w-fit">
            {pending ? "Saving…" : "Save preferences"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

/** Free-text assistant + form. Suggestions only pre-fill the form; saving stays explicit. */
export function PreferencesSection({ initial }: { initial: Preferences }) {
  const [values, setValues] = useState<Preferences>(initial);
  const [version, setVersion] = useState(0);
  const [source, setSource] = useState(() => JSON.stringify(initial));
  const [text, setText] = useState("");
  const [pending, setPending] = useState(false);
  // Reset only when the saved preferences really changed, not on every page refresh,
  // so unsaved edits survive other sections being saved.
  if (source !== JSON.stringify(initial)) {
    setSource(JSON.stringify(initial));
    setValues(initial);
    setVersion((v) => v + 1);
  }

  async function suggest() {
    setPending(true);
    const { data, error } = await api.POST("/api/v1/candidates/me/preferences/extract", { body: { text } });
    setPending(false);
    const { toast } = await import("sonner");
    if (error || !data) {
      toast.error("Couldn't read that. Try rephrasing.");
      return;
    }
    const merged: Preferences = { ...values };
    for (const [k, v] of Object.entries(data)) {
      if (v !== null && v !== undefined) (merged as Record<string, unknown>)[k] = v;
    }
    setValues(merged);
    setVersion((n) => n + 1);
    toast.success("Suggestions added below. Review them, then save.");
  }

  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader>
          <CardTitle>Describe what you want</CardTitle>
          <CardDescription>
            For example: &ldquo;Remote backend roles in fintech, at least $150k, full-time only, no gambling
            companies.&rdquo;
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3">
          <textarea
            aria-label="Describe your ideal job"
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={3}
            maxLength={2000}
            className="w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
          />
          <Button
            variant="outline"
            className="w-fit"
            disabled={pending || text.trim().length < 3}
            onClick={suggest}
          >
            {pending ? "Reading…" : "Suggest preferences"}
          </Button>
        </CardContent>
      </Card>
      <PreferencesForm key={version} initial={values} />
    </div>
  );
}
