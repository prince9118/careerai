"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { COMPANY_SIZES, nativeSelectClass, optional, type CompanySize } from "@/components/company-fields";
import { Field, FormError } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api/client";
import { fieldErrors, problemMessage, type Problem } from "@/lib/api/types";

export function CreateCompanyForm() {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState<Problem>();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setPending(true);
    setProblem(undefined);
    const { error } = await api.POST("/api/v1/companies", {
      body: {
        name: String(f.get("name") ?? "").trim(),
        website: optional(f.get("website")),
        industry: optional(f.get("industry")),
        size_range: optional(f.get("size_range")) as CompanySize | undefined,
        hq_city: optional(f.get("hq_city")),
        hq_country: optional(f.get("hq_country")),
      },
    });
    if (error) {
      setProblem(error as unknown as Problem);
      setPending(false);
      return;
    }
    router.replace("/company/dashboard");
    router.refresh();
  }

  const errors = fieldErrors(problem);
  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <FormError message={problem && !Object.keys(errors).length ? problemMessage(problem) : null} />
      <Field label="Company name" name="name" required error={errors.name} />
      <Field
        label="Website"
        name="website"
        type="url"
        placeholder="https://example.com"
        error={errors.website}
      />
      <div className="grid grid-cols-2 gap-3">
        <Field label="Industry" name="industry" placeholder="Software" error={errors.industry} />
        <div className="grid gap-1.5">
          <Label htmlFor="field-size_range">Company size</Label>
          <select id="field-size_range" name="size_range" className={nativeSelectClass} defaultValue="">
            <option value="">Select…</option>
            {COMPANY_SIZES.map((s) => (
              <option key={s} value={s}>
                {s} employees
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="grid grid-cols-[1fr_7rem] gap-3">
        <Field label="Headquarters city" name="hq_city" error={errors.hq_city} />
        <Field
          label="Country code"
          name="hq_country"
          placeholder="US"
          maxLength={2}
          error={errors.hq_country}
        />
      </div>
      <Button type="submit" disabled={pending} className="h-9">
        {pending ? "Creating…" : "Create company"}
      </Button>
    </form>
  );
}
