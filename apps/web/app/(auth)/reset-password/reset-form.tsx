"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { Field, FormError } from "@/components/forms";
import { Button, buttonVariants } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { fieldErrors, problemMessage, type Problem } from "@/lib/api/types";

export function ResetPasswordForm() {
  const token = useSearchParams().get("token") ?? "";
  const [done, setDone] = useState(false);
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState<Problem>();

  if (done) {
    return (
      <div className="grid gap-4 text-sm">
        <p>Your password has been changed.</p>
        <Link href="/login" className={buttonVariants()}>
          Log in
        </Link>
      </div>
    );
  }

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setPending(true);
    const new_password = String(new FormData(e.currentTarget).get("new_password"));
    const { error } = await api.POST("/api/v1/auth/password/reset", { body: { token, new_password } });
    setPending(false);
    if (error) setProblem(error as unknown as Problem);
    else setDone(true);
  }

  const errors = fieldErrors(problem);
  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <FormError message={problem && !errors.new_password ? problemMessage(problem) : null} />
      <Field
        label="New password"
        name="new_password"
        type="password"
        autoComplete="new-password"
        minLength={10}
        required
        hint="At least 10 characters."
        error={errors.new_password}
      />
      <Button type="submit" disabled={pending || !token} className="h-9">
        {pending ? "Saving…" : "Set new password"}
      </Button>
    </form>
  );
}
