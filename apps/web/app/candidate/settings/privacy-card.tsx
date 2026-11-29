"use client";

import { EyeIcon, EyeOffIcon } from "lucide-react";
import { useState } from "react";

import { SelectField } from "@/components/controls";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/client";
import type { ConsentOut, PrivacyOut } from "@/lib/api/types";
import { useAction } from "@/lib/use-action";
import { cn } from "@/lib/utils";

export function PrivacyCard({ privacy, consents }: { privacy: PrivacyOut; consents: ConsentOut[] }) {
  const { run, pending } = useAction();
  const [visibility, setVisibility] = useState(privacy.visibility);
  const [consent, setConsent] = useState(false);
  const alreadyConsented = consents.some((c) => c.consent_type === "discoverability" && c.granted);
  const needsConsent =
    visibility === "discoverable" && privacy.visibility !== "discoverable" && !alreadyConsented;

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    await run(
      () =>
        api.PUT("/api/v1/candidates/me/privacy", {
          body: {
            visibility,
            job_search_status: f.get("job_search_status") as PrivacyOut["job_search_status"],
            share_salary_on_apply: f.get("share_salary_on_apply") === "on",
            discoverability_consent: consent,
          },
        }),
      { success: "Privacy settings saved" },
    );
  }

  const options = [
    {
      value: "private" as const,
      icon: EyeOffIcon,
      title: "Private",
      body: "Companies see you only after you apply to one of their jobs.",
    },
    {
      value: "discoverable" as const,
      icon: EyeIcon,
      title: "Discoverable",
      body: "Recruiters can find an anonymous summary (skills, experience, region). Name, contact details and resume stay hidden until you apply or accept their request.",
    },
  ];

  return (
    <Card>
      <CardHeader>
        <CardTitle>Visibility</CardTitle>
        <CardDescription>You can change this at any time.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="grid gap-4">
          <fieldset className="grid gap-2 sm:grid-cols-2">
            <legend className="sr-only">Profile visibility</legend>
            {options.map(({ value, icon: Icon, title, body }) => (
              <label
                key={value}
                className={cn(
                  "flex cursor-pointer flex-col gap-1 rounded-lg border p-4 text-sm transition-colors",
                  "has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50",
                  visibility === value ? "border-brand bg-brand-soft shadow-glow-sm" : "hover:bg-muted",
                )}
              >
                <input
                  type="radio"
                  name="visibility"
                  value={value}
                  checked={visibility === value}
                  onChange={() => setVisibility(value)}
                  className="sr-only"
                />
                <span className="flex items-center gap-2 font-medium">
                  <Icon className="size-4" /> {title}
                </span>
                <span className="text-muted-foreground">{body}</span>
              </label>
            ))}
          </fieldset>
          {needsConsent && (
            <label className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-800 dark:bg-amber-950/40">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
                className="mt-0.5 size-4 accent-primary"
              />
              <span>
                I agree that companies on CareerPilot can find an anonymised version of my profile and send me
                contact requests.
              </span>
            </label>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField
              label="Job search status"
              name="job_search_status"
              defaultValue={privacy.job_search_status}
              options={[
                { value: "active", label: "Actively looking" },
                { value: "open", label: "Open to offers" },
                { value: "not_looking", label: "Not looking (hidden from search)" },
              ]}
            />
            <label className="flex items-center gap-2 self-end pb-1.5 text-sm">
              <input
                type="checkbox"
                name="share_salary_on_apply"
                defaultChecked={privacy.share_salary_on_apply}
                className="size-4 accent-primary"
              />
              Share my salary expectation when I apply
            </label>
          </div>
          <Button type="submit" disabled={pending || (needsConsent && !consent)} className="w-fit">
            {pending ? "Saving…" : "Save visibility"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
