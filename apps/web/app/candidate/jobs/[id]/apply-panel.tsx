"use client";

import { ExternalLinkIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { nativeSelectClass } from "@/components/company-fields";
import { ProviderNote, useApplicationNoteDraft } from "@/components/ai/ai-tools";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api/client";
import { problemMessage } from "@/lib/api/types";

type ResumeOpt = { id: string; original_filename: string; is_primary: boolean };

export function ApplyPanel({
  jobId,
  companyName,
  appliedStatus,
  externalUrl,
  resumes,
  gated,
}: {
  jobId: string;
  companyName: string;
  appliedStatus: string | null;
  externalUrl?: string | null;
  resumes: ResumeOpt[];
  gated: boolean;
}) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const primary = resumes.find((r) => r.is_primary) ?? resumes[0];
  const [resumeId, setResumeId] = useState(primary?.id ?? "");
  const [letter, setLetter] = useState("");
  const note = useApplicationNoteDraft(jobId);
  const [noteInfo, setNoteInfo] = useState<{ provider: string; warnings: string[] } | null>(null);

  async function draftNote() {
    const d = await note.draft();
    if (d) {
      setLetter(d.text);
      setNoteInfo({ provider: d.provider, warnings: d.warnings ?? [] });
    }
  }

  if (externalUrl) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Apply</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 text-sm">
          <a
            href={externalUrl}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonVariants({ className: "w-full" })}
          >
            Apply on {companyName}&apos;s site
            <ExternalLinkIcon />
          </a>
          <p className="text-xs text-muted-foreground">
            Listed from {companyName}&apos;s public careers page. You apply there; your CareerPilot profile is
            not shared.
          </p>
        </CardContent>
      </Card>
    );
  }

  if (appliedStatus) {
    return (
      <Card>
        <CardContent className="grid gap-2 text-sm">
          <p className="font-medium">You applied to this job.</p>
          <Link
            href="/candidate/applications"
            className={buttonVariants({ variant: "outline", size: "sm", className: "w-fit" })}
          >
            Track application
          </Link>
        </CardContent>
      </Card>
    );
  }

  async function submit() {
    setPending(true);
    const { error } = await api.POST("/api/v1/applications", {
      body: { job_id: jobId, resume_id: resumeId || null, cover_letter: letter.trim() || null },
    });
    setPending(false);
    if (error) {
      toast.error(problemMessage(error));
      return;
    }
    toast.success(`Application sent to ${companyName}`);
    router.refresh();
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Apply</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3 text-sm">
        {!open ? (
          <>
            {gated && (
              <p className="text-muted-foreground">This role conflicts with one of your dealbreakers.</p>
            )}
            <Button onClick={() => setOpen(true)}>Apply now</Button>
          </>
        ) : (
          <>
            {resumes.length > 0 ? (
              <div className="grid gap-1.5">
                <Label htmlFor="apply-resume">Resume</Label>
                <select
                  id="apply-resume"
                  value={resumeId}
                  onChange={(e) => setResumeId(e.target.value)}
                  className={nativeSelectClass}
                >
                  {resumes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.original_filename}
                      {r.is_primary ? " (primary)" : ""}
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <p className="text-muted-foreground">
                No resume uploaded.{" "}
                <Link href="/candidate/resume" className="underline">
                  Add one
                </Link>{" "}
                to strengthen your application.
              </p>
            )}
            <div className="grid gap-1.5">
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor="apply-letter">Note to the hiring team (optional)</Label>
                <Button size="xs" variant="ghost" onClick={draftNote} disabled={note.pending}>
                  {note.pending ? "Drafting…" : "Draft with AI"}
                </Button>
              </div>
              <textarea
                id="apply-letter"
                rows={4}
                maxLength={5000}
                value={letter}
                onChange={(e) => setLetter(e.target.value)}
                className="w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
              />
              {noteInfo && (
                <>
                  {noteInfo.warnings.map((w) => (
                    <p key={w} className="text-xs text-muted-foreground">
                      {w}
                    </p>
                  ))}
                  <ProviderNote provider={noteInfo.provider} audience="candidate" />
                </>
              )}
            </div>
            <p className="rounded-lg bg-muted/60 p-2.5 text-xs text-muted-foreground">
              Applying shares your full profile, contact details and the selected resume with{" "}
              <strong>{companyName}</strong> only. You can withdraw and revoke their access at any time.
            </p>
            <div className="flex gap-2">
              <Button onClick={submit} disabled={pending}>
                {pending ? "Sending…" : "Send application"}
              </Button>
              <Button variant="ghost" onClick={() => setOpen(false)}>
                Cancel
              </Button>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
