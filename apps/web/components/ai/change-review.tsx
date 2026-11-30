"use client";

import { CheckCheckIcon, CheckIcon, ShieldCheckIcon, XIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemMessage } from "@/lib/api/types";
import { cn } from "@/lib/utils";

type Change = components["schemas"]["ResumeChange"];
type Decision = "accepted" | "rejected" | undefined;

/** Word-level diff (longest common subsequence): what stayed, what went, what was added. */
function diff(before: string, after: string): { a: [string, boolean][]; b: [string, boolean][] } {
  const x = before.split(/(\s+)/).filter(Boolean);
  const y = after.split(/(\s+)/).filter(Boolean);
  const dp = Array.from({ length: x.length + 1 }, () => new Array<number>(y.length + 1).fill(0));
  for (let i = x.length - 1; i >= 0; i--)
    for (let j = y.length - 1; j >= 0; j--)
      dp[i]![j] = x[i] === y[j] ? dp[i + 1]![j + 1]! + 1 : Math.max(dp[i + 1]![j]!, dp[i]![j + 1]!);
  const a: [string, boolean][] = [];
  const b: [string, boolean][] = [];
  let i = 0;
  let j = 0;
  while (i < x.length && j < y.length) {
    if (x[i] === y[j]) {
      a.push([x[i]!, false]);
      b.push([y[j]!, false]);
      i++;
      j++;
    } else if (dp[i + 1]![j]! >= dp[i]![j + 1]!) a.push([x[i++]!, true]);
    else b.push([y[j++]!, true]);
  }
  while (i < x.length) a.push([x[i++]!, true]);
  while (j < y.length) b.push([y[j++]!, true]);
  return { a, b };
}

function Words({ parts, tone }: { parts: [string, boolean][]; tone: "removed" | "added" }) {
  return (
    <>
      {parts.map(([w, changed], k) =>
        changed && w.trim() ? (
          <mark
            key={k}
            className={cn(
              "rounded px-0.5",
              tone === "removed"
                ? "bg-destructive/15 text-foreground line-through decoration-destructive/60"
                : "bg-success/15 text-foreground",
            )}
          >
            {w}
          </mark>
        ) : (
          <span key={k}>{w}</span>
        ),
      )}
    </>
  );
}

/**
 * Review each proposed edit as before -> after, accept or reject it, then apply the accepted
 * ones to the profile. Adapted, with the author's permission, from the tailored-resume review
 * in anand9125/elip.yc.
 */
export function ChangeReview({ changes, onApplied }: { changes: Change[]; onApplied?: () => void }) {
  const router = useRouter();
  const [decisions, setDecisions] = useState<Record<string, Decision>>({});
  const [pending, setPending] = useState(false);
  const accepted = changes.filter((c) => decisions[c.id] === "accepted");
  const undecided = changes.filter((c) => !decisions[c.id]).length;
  const decide = (id: string, d: Decision) =>
    setDecisions((m) => ({ ...m, [id]: m[id] === d ? undefined : d }));

  async function apply() {
    if (accepted.length === 0) return;
    setPending(true);
    const body = Object.fromEntries(accepted.map((c) => [c.field, c.after]));
    const { error } = await api.PATCH("/api/v1/candidates/me/profile", { body });
    setPending(false);
    if (error) {
      toast.error(problemMessage(error));
      return;
    }
    toast.success(`Applied ${accepted.length} change${accepted.length === 1 ? "" : "s"} to your profile`);
    onApplied?.();
    router.refresh();
  }

  if (changes.length === 0) {
    return <p className="text-muted-foreground">Your profile already leads with what this role asks for.</p>;
  }

  return (
    <section className="@container grid gap-4" aria-label="Review each change">
      <div>
        <p className="font-medium">Review each change</p>
        <p className="text-muted-foreground">
          Accept the changes you agree with. Nothing is used until you approve.
        </p>
      </div>
      <p className="flex items-center gap-2 rounded-xl border p-3 text-xs">
        <ShieldCheckIcon className="size-4 shrink-0 text-success" aria-hidden />
        Every change only reuses what is already on your profile; nothing new is claimed.
      </p>
      <div className="flex items-center justify-between gap-2 text-sm">
        <span>
          {undecided} of {changes.length} changes left to decide.
        </span>
        <Button
          size="sm"
          variant="outline"
          onClick={() => setDecisions(Object.fromEntries(changes.map((c) => [c.id, "accepted" as const])))}
        >
          <CheckCheckIcon /> Accept all
        </Button>
      </div>
      <ol className="grid gap-3">
        {changes.map((c, i) => {
          const { a, b } = diff(c.before, c.after);
          const d = decisions[c.id];
          return (
            <li
              key={c.id}
              className={cn("grid gap-3 rounded-2xl border p-4", d === "rejected" && "opacity-60")}
            >
              <p className="font-medium">
                {i + 1}. {c.label}
              </p>
              <div className="grid gap-3 @xl:grid-cols-2">
                <div className="grid gap-1">
                  <span className="text-xs tracking-wide text-muted-foreground uppercase">Before</span>
                  <p className="rounded-lg bg-secondary/60 p-3 leading-relaxed">
                    {c.before ? (
                      <Words parts={a} tone="removed" />
                    ) : (
                      <em className="text-muted-foreground">Empty</em>
                    )}
                  </p>
                </div>
                <div className="grid gap-1">
                  <span className="text-xs tracking-wide text-muted-foreground uppercase">After</span>
                  <p className="rounded-lg bg-secondary/60 p-3 leading-relaxed">
                    <Words parts={b} tone="added" />
                  </p>
                </div>
              </div>
              <p className="text-muted-foreground">Why: {c.why}</p>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant={d === "accepted" ? "default" : "outline"}
                  aria-pressed={d === "accepted"}
                  onClick={() => decide(c.id, "accepted")}
                >
                  <CheckIcon /> Accept
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  aria-pressed={d === "rejected"}
                  onClick={() => decide(c.id, "rejected")}
                >
                  <XIcon /> Reject
                </Button>
              </div>
            </li>
          );
        })}
      </ol>
      <div className="sticky bottom-3 flex flex-wrap items-center justify-between gap-3 rounded-2xl border bg-card p-3 shadow-[0_8px_24px_-12px_rgb(0_0_0/0.25)]">
        <span className="text-sm text-muted-foreground">
          {undecided > 0
            ? `Approving now leaves out the ${undecided} undecided change${undecided === 1 ? "" : "s"}.`
            : `${accepted.length} change${accepted.length === 1 ? "" : "s"} ready.`}
        </span>
        <Button size="sm" onClick={apply} disabled={pending || accepted.length === 0}>
          <CheckIcon /> {pending ? "Applying…" : "Approve and apply"}
        </Button>
      </div>
    </section>
  );
}
