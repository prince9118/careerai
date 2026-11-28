"use client";

import { BookmarkCheckIcon, BookmarkIcon } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { useAction } from "@/lib/use-action";

export function SaveJobButton({ jobId, saved: initial }: { jobId: string; saved: boolean }) {
  const [saved, setSaved] = useState(initial);
  const { run, pending } = useAction();
  const path = { params: { path: { job_id: jobId } } };

  async function toggle() {
    const next = !saved;
    setSaved(next); // optimistic
    const ok = await run(
      () =>
        next
          ? api.PUT("/api/v1/candidates/me/saved-jobs/{job_id}", path)
          : api.DELETE("/api/v1/candidates/me/saved-jobs/{job_id}", path),
      { refresh: false },
    );
    if (!ok) setSaved(!next);
  }

  return (
    <Button
      variant={saved ? "secondary" : "ghost"}
      size="icon"
      aria-pressed={saved}
      aria-label={saved ? "Unsave job" : "Save job"}
      disabled={pending}
      onClick={toggle}
    >
      {saved ? <BookmarkCheckIcon /> : <BookmarkIcon />}
    </Button>
  );
}
