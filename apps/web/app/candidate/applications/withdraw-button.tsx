"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { api } from "@/lib/api/client";
import { useAction } from "@/lib/use-action";

export function WithdrawButton({ applicationId, jobTitle }: { applicationId: string; jobTitle: string }) {
  const [open, setOpen] = useState(false);
  const [revoke, setRevoke] = useState(true);
  const { run, pending } = useAction();

  async function withdraw() {
    const ok = await run(
      () =>
        api.POST("/api/v1/candidates/me/applications/{application_id}/withdraw", {
          params: { path: { application_id: applicationId } },
          body: { revoke_access: revoke },
        }),
      { success: "Application withdrawn" },
    );
    if (ok) setOpen(false);
  }

  return (
    <>
      <Button variant="ghost" size="sm" onClick={() => setOpen(true)}>
        Withdraw
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Withdraw from {jobTitle}?</DialogTitle>
            <DialogDescription>
              The company will be told you withdrew. This can&apos;t be undone.
            </DialogDescription>
          </DialogHeader>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={revoke}
              onChange={(e) => setRevoke(e.target.checked)}
              className="mt-0.5 size-4 accent-primary"
            />
            Also revoke this company&apos;s access to my profile. They keep only what I submitted with this
            application.
          </label>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>
              Keep application
            </Button>
            <Button variant="destructive" onClick={withdraw} disabled={pending}>
              {pending ? "Withdrawing…" : "Withdraw"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
