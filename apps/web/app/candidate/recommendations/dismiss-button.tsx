"use client";

import { EyeOffIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { useAction } from "@/lib/use-action";

export function DismissButton({ jobId }: { jobId: string }) {
  const { run, pending } = useAction();
  return (
    <Button
      variant="ghost"
      size="sm"
      disabled={pending}
      onClick={() =>
        run(
          () =>
            api.POST("/api/v1/candidates/me/recommendations/{job_id}/dismiss", {
              params: { path: { job_id: jobId } },
            }),
          { success: "Hidden. We won't recommend this job again." },
        )
      }
    >
      <EyeOffIcon /> Not interested
    </Button>
  );
}
