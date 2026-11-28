"use client";

import { useState } from "react";

import { REJECTION_REASONS, stageLabel } from "@/components/applications/stage";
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
import type { components } from "@/lib/api/schema";
import { useAction } from "@/lib/use-action";

export function StageActions({ applicationId, allowed }: { applicationId: string; allowed: string[] }) {
  const { run, pending } = useAction();
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("skills");
  const [note, setNote] = useState("");

  type TransitionBody = components["schemas"]["TransitionIn"];

  const move = (to: string, extra: Partial<TransitionBody> = {}) =>
    run(
      () =>
        api.POST("/api/v1/company/applications/{application_id}/transition", {
          params: { path: { application_id: applicationId } },
          body: { notify_candidate: true, ...extra, to_stage: to as TransitionBody["to_stage"] },
        }),
      { success: `Moved to ${stageLabel(to)}` },
    );

  if (allowed.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-2">
      {allowed
        .filter((s) => s !== "rejected")
        .map((s) => (
          <Button
            key={s}
            size="sm"
            variant={s === "hired" || s === "offer" ? "default" : "outline"}
            disabled={pending}
            onClick={() => move(s)}
          >
            {s === "screening" && allowed.length === 1 ? "Reopen" : `Move to ${stageLabel(s)}`}
          </Button>
        ))}
      {allowed.includes("rejected") && (
        <Button size="sm" variant="ghost" disabled={pending} onClick={() => setRejecting(true)}>
          Reject
        </Button>
      )}
      <Dialog open={rejecting} onOpenChange={setRejecting}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Reject this application?</DialogTitle>
            <DialogDescription>
              The candidate sees &ldquo;Not selected&rdquo;. Your reason and note stay internal.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-3">
            <div className="grid gap-1.5">
              <Label htmlFor="reject-reason">Reason</Label>
              <select
                id="reject-reason"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className={nativeSelectClass}
              >
                {REJECTION_REASONS.map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="reject-note">Internal note (optional)</Label>
              <textarea
                id="reject-note"
                rows={3}
                maxLength={1000}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className="w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setRejecting(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              disabled={pending}
              onClick={async () => {
                const ok = await move("rejected", {
                  reason_code: reason as TransitionBody["reason_code"],
                  reason_text: note.trim() || null,
                });
                if (ok) setRejecting(false);
              }}
            >
              Reject
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
