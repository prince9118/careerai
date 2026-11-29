"use client";

import {
  DownloadIcon,
  FileTextIcon,
  RefreshCwIcon,
  SparklesIcon,
  StarIcon,
  Trash2Icon,
  UploadIcon,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/client";
import type { ResumeOut } from "@/lib/api/types";
import { useAction } from "@/lib/use-action";
import { cn } from "@/lib/utils";

import { ImportDialog } from "./import-dialog";

const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });

function size(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.round(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

const STATUS_LABEL: Record<ResumeOut["status"], string> = {
  uploaded: "Uploaded",
  processing: "Reading…",
  parsed: "Ready to import",
  failed: "Could not read",
};

export function ResumeManager({ resumes }: { resumes: ResumeOut[] }) {
  const { run, pending } = useAction();
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [reviewing, setReviewing] = useState<ResumeOut | null>(null);
  const router = useRouter();
  const busy = resumes.some((r) => r.status === "uploaded" || r.status === "processing");

  // While a resume is being read in the background, refresh until it finishes.
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(() => router.refresh(), 2000);
    return () => clearInterval(t);
  }, [busy, router]);

  async function upload(file: File | undefined) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    await run(
      () =>
        api.POST("/api/v1/candidates/me/resumes", {
          // openapi-fetch sends FormData as-is so the browser sets the multipart boundary.
          body: form as unknown as { file: string },
          bodySerializer: (b) => b as unknown as FormData,
        }),
      { success: `${file.name} uploaded` },
    );
    if (input.current) input.current.value = "";
  }

  return (
    <div className="grid gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Upload</CardTitle>
          <CardDescription>The file type is checked from its contents, not its name.</CardDescription>
        </CardHeader>
        <CardContent>
          <label
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              upload(e.dataTransfer.files[0]);
            }}
            className={cn(
              "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-8 text-center text-sm transition-colors",
              "has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50",
              dragging ? "border-brand bg-brand-soft shadow-glow-sm" : "hover:bg-muted/50",
            )}
          >
            <UploadIcon className="size-6 text-muted-foreground" />
            <span className="font-medium">
              {pending ? "Uploading…" : "Drop a resume here or click to browse"}
            </span>
            <span className="text-muted-foreground">PDF or DOCX, up to 5 MB</span>
            <input
              ref={input}
              type="file"
              accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              className="sr-only"
              aria-label="Choose resume file"
              disabled={pending}
              onChange={(e) => upload(e.target.files?.[0])}
            />
          </label>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Your resumes</CardTitle>
        </CardHeader>
        <CardContent>
          {resumes.length === 0 ? (
            <p className="text-sm text-muted-foreground">No resumes uploaded yet.</p>
          ) : (
            <ul className="divide-y">
              {resumes.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center gap-3 py-3">
                  <FileTextIcon className="size-5 shrink-0 text-muted-foreground" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{r.original_filename}</p>
                    <p className="text-xs text-muted-foreground">
                      {r.status === "failed" && r.parse_error ? `${r.parse_error} · ` : ""}
                      {size(r.size_bytes)} · uploaded {dateFmt.format(new Date(r.created_at))}
                    </p>
                  </div>
                  {r.is_primary && <Badge>Primary</Badge>}
                  <Badge variant={r.status === "failed" ? "destructive" : "outline"}>
                    {STATUS_LABEL[r.status]}
                  </Badge>
                  <div className="flex gap-1">
                    {r.status === "parsed" && (
                      <Button size="sm" onClick={() => setReviewing(r)}>
                        <SparklesIcon /> {r.applied_to_profile_at ? "Import again" : "Review & import"}
                      </Button>
                    )}
                    {(r.status === "parsed" || r.status === "failed") && (
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={`Re-read ${r.original_filename}`}
                        title="Re-read"
                        onClick={() =>
                          run(
                            () =>
                              api.POST("/api/v1/candidates/me/resumes/{resume_id}/reparse", {
                                params: { path: { resume_id: r.id } },
                              }),
                            { success: "Reading resume again" },
                          )
                        }
                      >
                        <RefreshCwIcon />
                      </Button>
                    )}
                    {!r.is_primary && (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() =>
                          run(
                            () =>
                              api.POST("/api/v1/candidates/me/resumes/{resume_id}/primary", {
                                params: { path: { resume_id: r.id } },
                              }),
                            { success: "Primary resume updated" },
                          )
                        }
                      >
                        <StarIcon /> Make primary
                      </Button>
                    )}
                    <a
                      href={`/api/v1/candidates/me/resumes/${r.id}/file`}
                      className="inline-flex size-7 items-center justify-center rounded-md hover:bg-muted"
                      aria-label={`Download ${r.original_filename}`}
                    >
                      <DownloadIcon className="size-4" />
                    </a>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Delete ${r.original_filename}`}
                      onClick={() => {
                        if (!window.confirm(`Delete ${r.original_filename}?`)) return;
                        run(
                          () =>
                            api.DELETE("/api/v1/candidates/me/resumes/{resume_id}", {
                              params: { path: { resume_id: r.id } },
                            }),
                          { success: "Resume deleted" },
                        );
                      }}
                    >
                      <Trash2Icon />
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <ImportDialog resume={reviewing} onClose={() => setReviewing(null)} />
    </div>
  );
}
