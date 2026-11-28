"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { buttonVariants } from "@/components/ui/button";
import { api } from "@/lib/api/client";

export function VerifyEmail() {
  const token = useSearchParams().get("token") ?? "";
  const [state, setState] = useState<"pending" | "ok" | "failed">(token ? "pending" : "failed");
  const started = useRef(false);

  useEffect(() => {
    // Tokens are single-use: guard against double invocation in development.
    if (!token || started.current) return;
    started.current = true;
    api.POST("/api/v1/auth/verify-email", { body: { token } }).then(({ error }) => {
      setState(error ? "failed" : "ok");
    });
  }, [token]);

  if (state === "pending") return <p className="text-sm text-muted-foreground">Verifying…</p>;
  return (
    <div className="grid gap-4 text-sm">
      <p>
        {state === "ok"
          ? "Thanks! Your email address is verified."
          : "This verification link is invalid or has expired."}
      </p>
      <Link href="/onboarding" className={buttonVariants()}>
        Continue
      </Link>
    </div>
  );
}
