"use client";

import { BriefcaseBusinessIcon, UserRoundIcon } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Field, FormError } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { fieldErrors, problemMessage, type Problem } from "@/lib/api/types";
import { portalHome, TERMS_VERSION } from "@/lib/portal";
import { safeNext } from "@/lib/safe-redirect";
import { cn } from "@/lib/utils";

type AccountType = "candidate" | "company_member";

const OPTIONS: { value: AccountType; label: string; hint: string; icon: typeof UserRoundIcon }[] = [
  { value: "candidate", label: "I'm job hunting", hint: "Candidate account", icon: UserRoundIcon },
  { value: "company_member", label: "I'm hiring", hint: "Company account", icon: BriefcaseBusinessIcon },
];

export function RegisterForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next");
  const presetEmail = params.get("email") ?? "";
  const [accountType, setAccountType] = useState<AccountType>(
    params.get("type") === "company" ? "company_member" : "candidate",
  );
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState<Problem>();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    if (!form.get("terms")) {
      setProblem({ status: 422, code: "terms_required", detail: "Please accept the terms to continue." });
      return;
    }
    setPending(true);
    setProblem(undefined);
    const { data, error } = await api.POST("/api/v1/auth/register", {
      body: {
        email: String(form.get("email")),
        password: String(form.get("password")),
        full_name: String(form.get("full_name")),
        account_type: accountType,
        accept_terms_version: TERMS_VERSION,
      },
    });
    if (error || !data) {
      setProblem(error as unknown as Problem);
      setPending(false);
      return;
    }
    router.replace(safeNext(next, portalHome(data)));
    router.refresh();
  }

  const errors = fieldErrors(problem);
  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <fieldset className="grid grid-cols-2 gap-2">
        <legend className="sr-only">Account type</legend>
        {OPTIONS.map(({ value, label, hint, icon: Icon }) => (
          <label
            key={value}
            className={cn(
              "flex cursor-pointer flex-col gap-1 rounded-lg border p-3 text-sm transition-colors",
              "has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50",
              accountType === value ? "border-brand bg-brand-soft shadow-glow-sm" : "hover:bg-muted",
            )}
          >
            <input
              type="radio"
              name="account_type"
              value={value}
              checked={accountType === value}
              onChange={() => setAccountType(value)}
              className="sr-only"
            />
            <Icon className="size-4" aria-hidden />
            <span className="font-medium">{label}</span>
            <span className="text-xs text-muted-foreground">{hint}</span>
          </label>
        ))}
      </fieldset>

      <FormError message={problem && !Object.keys(errors).length ? problemMessage(problem) : null} />
      <Field label="Full name" name="full_name" autoComplete="name" required error={errors.full_name} />
      <Field
        label={accountType === "company_member" ? "Work email" : "Email"}
        name="email"
        type="email"
        autoComplete="email"
        defaultValue={presetEmail}
        required
        error={errors.email}
      />
      <Field
        label="Password"
        name="password"
        type="password"
        autoComplete="new-password"
        required
        minLength={10}
        hint="At least 10 characters."
        error={errors.password}
      />
      <label className="flex items-start gap-2 text-sm text-muted-foreground">
        <input type="checkbox" name="terms" className="mt-0.5 size-4 accent-primary" />
        <span>I agree to the Terms of Service and Privacy Policy.</span>
      </label>
      <Button type="submit" disabled={pending} className="h-9">
        {pending ? "Creating account…" : "Create account"}
      </Button>
    </form>
  );
}
