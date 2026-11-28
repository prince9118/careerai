"use client";

import { ArchiveIcon, ExternalLinkIcon, RocketIcon, Trash2Icon, XCircleIcon } from "lucide-react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import type { CompanyJobOut } from "@/lib/api/types";
import { useAction } from "@/lib/use-action";

export function JobActions({ job, isAdmin }: { job: CompanyJobOut; isAdmin: boolean }) {
  const router = useRouter();
  const { run, pending } = useAction();
  const path = { params: { path: { job_id: job.id } } };
  const canPublish = job.status === "draft" || job.status === "closed";

  return (
    <div className="flex flex-wrap items-center gap-2">
      {canPublish && (
        <Button
          size="sm"
          disabled={pending}
          onClick={() =>
            run(() => api.POST("/api/v1/company/jobs/{job_id}/publish", path), {
              success: job.status === "closed" ? "Job reopened" : "Job published",
            })
          }
        >
          <RocketIcon /> {job.status === "closed" ? "Reopen" : "Publish"}
        </Button>
      )}
      {job.status === "published" && (
        <>
          <a
            href={`/candidate/jobs/${job.id}`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-7 items-center gap-1 rounded-md border px-2.5 text-[0.8rem] hover:bg-muted"
          >
            <ExternalLinkIcon className="size-3.5" /> Public page
          </a>
          <Button
            size="sm"
            variant="outline"
            disabled={pending}
            onClick={() =>
              run(() => api.POST("/api/v1/company/jobs/{job_id}/close", path), { success: "Job closed" })
            }
          >
            <XCircleIcon /> Close
          </Button>
        </>
      )}
      {isAdmin && job.status !== "archived" && job.status !== "draft" && (
        <Button
          size="sm"
          variant="ghost"
          disabled={pending}
          onClick={() => {
            if (!window.confirm("Archive this job? It will be hidden from candidates and your active list."))
              return;
            run(() => api.POST("/api/v1/company/jobs/{job_id}/archive", path), { success: "Job archived" });
          }}
        >
          <ArchiveIcon /> Archive
        </Button>
      )}
      {isAdmin && job.status === "draft" && (
        <Button
          size="sm"
          variant="ghost"
          disabled={pending}
          onClick={async () => {
            if (!window.confirm("Delete this draft permanently?")) return;
            const ok = await run(() => api.DELETE("/api/v1/company/jobs/{job_id}", path), {
              success: "Draft deleted",
              refresh: false,
            });
            if (ok) router.push("/company/jobs");
          }}
        >
          <Trash2Icon /> Delete draft
        </Button>
      )}
    </div>
  );
}
