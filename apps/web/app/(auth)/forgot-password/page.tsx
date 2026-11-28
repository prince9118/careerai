"use client";

import Link from "next/link";
import { useState } from "react";

import { Field, FormError } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/client";
import { problemMessage, type Problem } from "@/lib/api/types";

export default function ForgotPasswordPage() {
  const [sent, setSent] = useState(false);
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState<Problem>();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setPending(true);
    const email = String(new FormData(e.currentTarget).get("email"));
    const { error } = await api.POST("/api/v1/auth/password/forgot", { body: { email } });
    setPending(false);
    if (error) setProblem(error as unknown as Problem);
    else setSent(true);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">
          <h1>Reset your password</h1>
        </CardTitle>
        <CardDescription>
          {sent
            ? "If an account exists for that email, a reset link is on its way."
            : "We'll email you a link to choose a new password."}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        {!sent && (
          <form onSubmit={onSubmit} className="grid gap-4" noValidate>
            <FormError message={problem ? problemMessage(problem) : null} />
            <Field label="Email" name="email" type="email" autoComplete="email" required />
            <Button type="submit" disabled={pending} className="h-9">
              {pending ? "Sending…" : "Send reset link"}
            </Button>
          </form>
        )}
        <Link href="/login" className="text-center text-sm text-muted-foreground hover:underline">
          Back to log in
        </Link>
      </CardContent>
    </Card>
  );
}
