"use client";

import { useRouter } from "next/navigation";
import { SparklesIcon } from "lucide-react";
import { useRef, useState } from "react";

import { SelectField, TextAreaField } from "@/components/controls";
import { Field, FormError } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import type { CompanyJobOut, JobIn } from "@/lib/api/types";
import { fieldErrors, problemMessage, type Problem } from "@/lib/api/types";
import { EMPLOYMENT_TYPES, SENIORITY, WORK_MODES } from "@/lib/labels";
import { toast } from "sonner";

function num(f: FormData, k: string): number | null {
  const v = String(f.get(k) ?? "").trim();
  return v === "" ? null : Number(v);
}

function text(f: FormData, k: string): string | null {
  const v = String(f.get(k) ?? "").trim();
  return v === "" ? null : v;
}

/** Create (no job) or edit (job given) the job's details. */
export function JobForm({ job }: { job?: CompanyJobOut }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [generating, setGenerating] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);

  /** Drafts a description from the title, settings and the current text as the brief. */
  async function generate() {
    const form = formRef.current;
    if (!form) return;
    const f = new FormData(form);
    const title = String(f.get("title") ?? "").trim();
    if (title.length < 2) {
      toast.error("Add a job title first");
      return;
    }
    const area = form.elements.namedItem("description_md") as HTMLTextAreaElement | null;
    if (area && area.value.trim().length > 200 && !window.confirm("Replace the current description?")) return;
    setGenerating(true);
    const { data, error } = await api.POST("/api/v1/company/jobs/generate-description", {
      body: {
        title,
        brief: area?.value ?? "",
        seniority: (text(f, "seniority") as JobIn["seniority"]) ?? null,
        work_mode: f.get("work_mode") as JobIn["work_mode"],
        skills: job?.requirements.map((r) => r.name) ?? [],
      },
    });
    setGenerating(false);
    if (error || !data) {
      toast.error(problemMessage(error));
      return;
    }
    if (area) area.value = data.description_md;
    toast.success("Draft description generated. Review and edit before saving.");
  }
  const [problem, setProblem] = useState<Problem>();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const body: JobIn = {
      title: String(f.get("title") ?? "").trim(),
      description_md: String(f.get("description_md") ?? ""),
      employment_type: f.get("employment_type") as JobIn["employment_type"],
      work_mode: f.get("work_mode") as JobIn["work_mode"],
      location_city: text(f, "location_city"),
      location_country: text(f, "location_country"),
      seniority: (text(f, "seniority") as JobIn["seniority"]) ?? null,
      min_years: num(f, "min_years"),
      max_years: num(f, "max_years"),
      salary_min: num(f, "salary_min"),
      salary_max: num(f, "salary_max"),
      salary_currency: (text(f, "salary_currency") ?? "USD").toUpperCase(),
      salary_period: f.get("salary_period") as JobIn["salary_period"],
      salary_visible: f.get("salary_visible") === "on",
    };
    setPending(true);
    setProblem(undefined);
    const res = job
      ? await api.PATCH("/api/v1/company/jobs/{job_id}", { params: { path: { job_id: job.id } }, body })
      : await api.POST("/api/v1/company/jobs", { body });
    setPending(false);
    if (res.error || !res.data) {
      setProblem(res.error as unknown as Problem);
      return;
    }
    if (job) {
      toast.success("Job saved");
      router.refresh();
    } else {
      router.push(`/company/jobs/${res.data.id}`);
    }
  }

  const errors = fieldErrors(problem);
  const archived = job?.status === "archived";
  return (
    <form ref={formRef} onSubmit={onSubmit} className="grid gap-4">
      <FormError message={problem && !Object.keys(errors).length ? problemMessage(problem) : null} />
      <fieldset disabled={archived} className="grid gap-4">
        <Field label="Job title" name="title" defaultValue={job?.title} required error={errors.title} />
        <div className="grid gap-4 sm:grid-cols-3">
          <SelectField
            label="Work mode"
            name="work_mode"
            defaultValue={job?.work_mode ?? "remote"}
            options={[...WORK_MODES]}
          />
          <SelectField
            label="Employment type"
            name="employment_type"
            defaultValue={job?.employment_type ?? "full_time"}
            options={[...EMPLOYMENT_TYPES]}
          />
          <SelectField
            label="Seniority"
            name="seniority"
            defaultValue={job?.seniority ?? ""}
            options={[{ value: "", label: "Any" }, ...SENIORITY]}
          />
        </div>
        <div className="grid gap-4 sm:grid-cols-4">
          <Field label="City" name="location_city" defaultValue={job?.location_city ?? ""} />
          <Field
            label="Country code"
            name="location_country"
            defaultValue={job?.location_country ?? ""}
            maxLength={2}
          />
          <Field
            label="Min. years"
            name="min_years"
            type="number"
            min={0}
            max={50}
            step={0.5}
            defaultValue={job?.min_years ?? ""}
            error={errors.min_years}
          />
          <Field
            label="Max. years"
            name="max_years"
            type="number"
            min={0}
            max={50}
            step={0.5}
            defaultValue={job?.max_years ?? ""}
            error={errors.max_years}
          />
        </div>
        <div className="grid gap-4 sm:grid-cols-4">
          <Field
            label="Salary from"
            name="salary_min"
            type="number"
            min={0}
            step={1000}
            defaultValue={job?.salary_min ?? ""}
          />
          <Field
            label="Salary to"
            name="salary_max"
            type="number"
            min={0}
            step={1000}
            defaultValue={job?.salary_max ?? ""}
          />
          <Field
            label="Currency"
            name="salary_currency"
            defaultValue={job?.salary_currency ?? "USD"}
            maxLength={3}
          />
          <SelectField
            label="Per"
            name="salary_period"
            defaultValue={job?.salary_period ?? "year"}
            options={[
              { value: "year", label: "Year" },
              { value: "month", label: "Month" },
              { value: "hour", label: "Hour" },
            ]}
          />
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            name="salary_visible"
            defaultChecked={job?.salary_visible ?? true}
            className="size-4 accent-primary"
          />
          Show salary range to candidates
        </label>
        <div className="grid gap-2">
          <TextAreaField
            label="Description"
            name="description_md"
            defaultValue={job?.description_md ?? ""}
            rows={12}
            maxLength={20000}
            hint="Markdown supported. At least 50 characters to publish. Notes you type here are used as the brief for AI drafting."
          />
          {!archived && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="w-fit"
              disabled={generating}
              onClick={generate}
            >
              <SparklesIcon /> {generating ? "Drafting…" : "Draft with AI"}
            </Button>
          )}
        </div>
      </fieldset>
      {!archived && (
        <Button type="submit" disabled={pending} className="w-fit">
          {pending ? "Saving…" : job ? "Save details" : "Create draft"}
        </Button>
      )}
    </form>
  );
}
