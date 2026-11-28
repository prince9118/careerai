"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Field, FormError } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { fieldErrors, problemMessage, type Problem } from "@/lib/api/types";
import { portalHome } from "@/lib/portal";
import { safeNext } from "@/lib/safe-redirect";

export function LoginForm() {
  const router = useRouter();
  const next = useSearchParams().get("next");
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState<Problem>();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setPending(true);
    setProblem(undefined);
    const { data, error } = await api.POST("/api/v1/auth/login", {
      body: { email: String(form.get("email")), password: String(form.get("password")) },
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
      <FormError message={problem && !Object.keys(errors).length ? problemMessage(problem) : null} />
      <Field label="Email" name="email" type="email" autoComplete="email" required error={errors.email} />
      <div className="grid gap-1.5">
        <Field
          label="Password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          error={errors.password}
        />
        <Link
          href="/forgot-password"
          className="justify-self-end text-xs text-muted-foreground hover:underline"
        >
          Forgot password?
        </Link>
      </div>
      <Button type="submit" disabled={pending} className="h-9">
        {pending ? "Logging in…" : "Log in"}
      </Button>
    </form>
  );
}
