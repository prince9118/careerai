"use client";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { useAction } from "@/lib/use-action";

export function ContactRequestActions({ requestId, company }: { requestId: string; company: string }) {
  const { run, pending } = useAction();
  const respond = (decision: "accept" | "decline") =>
    run(
      () =>
        api.POST("/api/v1/candidates/me/contact-requests/{request_id}/{decision}", {
          params: { path: { request_id: requestId, decision } },
        }),
      { success: decision === "accept" ? `You're now connected with ${company}` : "Request declined" },
    );
  return (
    <div className="flex gap-2">
      <Button size="sm" disabled={pending} onClick={() => respond("accept")}>
        Accept
      </Button>
      <Button size="sm" variant="outline" disabled={pending} onClick={() => respond("decline")}>
        Decline
      </Button>
    </div>
  );
}
