"use client";

import { SendIcon } from "lucide-react";
import { useState } from "react";

import { ProviderNote, useOutreachDraft } from "@/components/ai/ai-tools";
import { nativeSelectClass } from "@/components/company-fields";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api/client";
import { useAction } from "@/lib/use-action";

export function ContactButton({
  candidateId,
  jobs,
  defaultJobId,
}: {
  candidateId: string;
  jobs: { id: string; title: string }[];
  defaultJobId?: string;
}) {
  const [open, setOpen] = useState(false);
  const [jobId, setJobId] = useState(defaultJobId ?? jobs[0]?.id ?? "");
  const [message, setMessage] = useState("");
  const { run, pending } = useAction();
  const outreach = useOutreachDraft(candidateId);
  const [draftProvider, setDraftProvider] = useState<string | null>(null);

  async function draft() {
    const d = await outreach.draft(jobId);
    if (d) {
      setMessage(d.message);
      setDraftProvider(d.provider);
    }
  }

  async function send() {
    const ok = await run(
      () =>
        api.POST("/api/v1/company/candidates/{candidate_id}/contact-requests", {
          params: { path: { candidate_id: candidateId } },
          body: { job_id: jobId || null, message: message.trim() },
        }),
      { success: "Request sent. You'll be notified if they accept." },
    );
    if (ok) setOpen(false);
  }

  return (
    <>
      <Button onClick={() => setOpen(true)}>
        <SendIcon /> Request contact
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Ask to connect</DialogTitle>
            <DialogDescription>
              If they accept, you&apos;ll see their full profile, contact details and resume.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-3">
            {jobs.length > 0 && (
              <div className="grid gap-1.5">
                <Label htmlFor="contact-job">About the role</Label>
                <select
                  id="contact-job"
                  value={jobId}
                  onChange={(e) => setJobId(e.target.value)}
                  className={nativeSelectClass}
                >
                  <option value="">General enquiry</option>
                  {jobs.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.title}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div className="grid gap-1.5">
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor="contact-message">Message</Label>
                {jobId && (
                  <Button size="xs" variant="ghost" onClick={draft} disabled={outreach.pending}>
                    {outreach.pending ? "Drafting…" : "Draft with AI"}
                  </Button>
                )}
              </div>
              <textarea
                id="contact-message"
                rows={4}
                minLength={10}
                maxLength={2000}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="Why you think they'd be a great fit…"
                className="w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
              />
              {draftProvider && <ProviderNote provider={draftProvider} audience="company" />}
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button onClick={send} disabled={pending || message.trim().length < 10}>
              Send request
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
