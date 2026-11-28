"use client";

import { COMPANY_SIZES, optional, type CompanySize } from "@/components/company-fields";
import { SelectField, TextAreaField } from "@/components/controls";
import { Field } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import type { CompanyOut } from "@/lib/api/types";
import { useAction } from "@/lib/use-action";

export function CompanyProfileForm({ company, readOnly }: { company: CompanyOut; readOnly: boolean }) {
  const { run, pending } = useAction();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    await run(
      () =>
        api.PATCH("/api/v1/company/profile", {
          body: {
            name: String(f.get("name") ?? "").trim(),
            website: optional(f.get("website")) ?? null,
            industry: optional(f.get("industry")) ?? null,
            size_range: (optional(f.get("size_range")) as CompanySize | undefined) ?? null,
            hq_city: optional(f.get("hq_city")) ?? null,
            hq_country: optional(f.get("hq_country")) ?? null,
            description: optional(f.get("description")) ?? null,
          },
        }),
      { success: "Company profile saved" },
    );
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4">
      <fieldset disabled={readOnly} className="grid gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Company name" name="name" defaultValue={company.name} required />
          <Field label="Website" name="website" type="url" defaultValue={company.website ?? ""} />
        </div>
        <div className="grid gap-4 sm:grid-cols-4">
          <Field label="Industry" name="industry" defaultValue={company.industry ?? ""} />
          <SelectField
            label="Size"
            name="size_range"
            defaultValue={company.size_range ?? ""}
            options={[
              { value: "", label: "Select…" },
              ...COMPANY_SIZES.map((s) => ({ value: s, label: `${s} employees` })),
            ]}
          />
          <Field label="HQ city" name="hq_city" defaultValue={company.hq_city ?? ""} />
          <Field
            label="Country code"
            name="hq_country"
            defaultValue={company.hq_country ?? ""}
            maxLength={2}
          />
        </div>
        <TextAreaField
          label="About"
          name="description"
          defaultValue={company.description ?? ""}
          rows={6}
          maxLength={5000}
          hint="What you build, how you work, and why people join."
        />
      </fieldset>
      {!readOnly && (
        <Button type="submit" disabled={pending} className="w-fit">
          {pending ? "Saving…" : "Save profile"}
        </Button>
      )}
    </form>
  );
}
