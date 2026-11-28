"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { FormError } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { problemMessage } from "@/lib/api/types";

export function AcceptInvitation({ token }: { token: string }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function accept() {
    setPending(true);
    const { error } = await api.POST("/api/v1/invitations/{token}/accept", {
      params: { path: { token } },
    });
    if (error) {
      setError(problemMessage(error));
      setPending(false);
      return;
    }
    router.replace("/company/dashboard");
    router.refresh();
  }

  return (
    <div className="grid gap-4">
      <FormError message={error} />
      <Button onClick={accept} disabled={pending} className="h-9">
        {pending ? "Joining…" : "Accept invitation"}
      </Button>
    </div>
  );
}
