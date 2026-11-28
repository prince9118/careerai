"use client";

import { PlusIcon, XIcon } from "lucide-react";
import { useState } from "react";

import { SelectField, TextAreaField } from "@/components/controls";
import { Field } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import type { ProfileOut, ProfileUpdate } from "@/lib/api/types";
import { SENIORITY } from "@/lib/labels";
import { useAction } from "@/lib/use-action";

type Link = { label: string; url: string };

export function BasicsForm({ profile }: { profile: ProfileOut }) {
  const { run, pending } = useAction();
  const [links, setLinks] = useState<Link[]>(profile.links as Link[]);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const text = (k: string) => {
      const v = String(f.get(k) ?? "").trim();
      return v === "" ? null : v;
    };
    const body: ProfileUpdate = {
      full_name: text("full_name") ?? undefined,
      headline: text("headline"),
      summary: text("summary"),
      phone: text("phone"),
      location_city: text("location_city"),
      location_country: text("location_country"),
      seniority: (text("seniority") as ProfileUpdate["seniority"]) ?? null,
      links: links.filter((l) => l.label.trim() && l.url.trim()),
    };
    await run(() => api.PATCH("/api/v1/candidates/me/profile", { body }), { success: "Profile saved" });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Basics</CardTitle>
        <CardDescription>Your name and contact details stay private until you share them.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Full name" name="full_name" defaultValue={profile.full_name} required />
            <Field
              label="Headline"
              name="headline"
              defaultValue={profile.headline ?? ""}
              placeholder="Senior backend engineer"
            />
          </div>
          <TextAreaField
            label="Summary"
            name="summary"
            defaultValue={profile.summary ?? ""}
            maxLength={5000}
            hint="A few sentences about what you do and what you're looking for."
          />
          <div className="grid gap-4 sm:grid-cols-4">
            <Field label="City" name="location_city" defaultValue={profile.location_city ?? ""} />
            <Field
              label="Country code"
              name="location_country"
              defaultValue={profile.location_country ?? ""}
              placeholder="US"
              maxLength={2}
            />
            <Field label="Phone" name="phone" type="tel" defaultValue={profile.phone ?? ""} />
            <SelectField
              label="Seniority"
              name="seniority"
              defaultValue={profile.seniority ?? ""}
              options={[{ value: "", label: "Select…" }, ...SENIORITY]}
            />
          </div>

          <fieldset className="grid gap-2">
            <legend className="mb-1 text-sm font-medium">Links</legend>
            {links.map((link, i) => (
              <div key={i} className="flex gap-2">
                <Input
                  aria-label={`Link ${i + 1} label`}
                  placeholder="GitHub"
                  className="w-32"
                  value={link.label}
                  onChange={(e) =>
                    setLinks(links.map((l, j) => (j === i ? { ...l, label: e.target.value } : l)))
                  }
                />
                <Input
                  aria-label={`Link ${i + 1} URL`}
                  placeholder="https://"
                  type="url"
                  value={link.url}
                  onChange={(e) =>
                    setLinks(links.map((l, j) => (j === i ? { ...l, url: e.target.value } : l)))
                  }
                />
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={`Remove link ${i + 1}`}
                  onClick={() => setLinks(links.filter((_, j) => j !== i))}
                >
                  <XIcon />
                </Button>
              </div>
            ))}
            {links.length < 8 && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="w-fit"
                onClick={() => setLinks([...links, { label: "", url: "" }])}
              >
                <PlusIcon /> Add link
              </Button>
            )}
          </fieldset>

          <Button type="submit" disabled={pending} className="w-fit">
            {pending ? "Saving…" : "Save basics"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
