"use client";

import { CalendarPlusIcon } from "lucide-react";
import { useState } from "react";

import { nativeSelectClass } from "@/components/company-fields";
import { Field } from "@/components/forms";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api/client";
import { useAction } from "@/lib/use-action";

type Interview = {
  id: string;
  round: number;
  kind: string;
  scheduled_at: string;
  duration_min: number;
  location_or_link?: string | null;
  status: string;
  outcome: string;
  feedback?: string | null;
};

const KINDS = ["screen", "technical", "onsite", "final", "other"];
const dateTimeFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function InterviewsCard({
  applicationId,
  interviews,
  closed,
}: {
  applicationId: string;
  interviews: Interview[];
  closed: boolean;
}) {
  const [adding, setAdding] = useState(false);
  const { run, pending } = useAction();

  async function schedule(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const local = String(f.get("when"));
    const ok = await run(
      () =>
        api.POST("/api/v1/company/applications/{application_id}/interviews", {
          params: { path: { application_id: applicationId } },
          body: {
            kind: f.get("kind") as never,
            scheduled_at: new Date(local).toISOString(),
            duration_min: Number(f.get("duration") || 45),
            location_or_link: String(f.get("where") ?? "").trim() || null,
          },
        }),
      { success: "Interview scheduled. The candidate has been notified." },
    );
    if (ok) setAdding(false);
  }

  const update = (id: string, body: Record<string, unknown>, success: string) =>
    run(
      () =>
        api.PATCH("/api/v1/company/interviews/{interview_id}", {
          params: { path: { interview_id: id } },
          body,
        }),
      {
        success,
      },
    );

  return (
    <Card>
      <CardHeader>
        <CardTitle>Interviews</CardTitle>
        {!closed && (
          <CardAction>
            <Button size="sm" variant="outline" onClick={() => setAdding(!adding)}>
              <CalendarPlusIcon /> Schedule
            </Button>
          </CardAction>
        )}
      </CardHeader>
      <CardContent className="grid gap-4">
        {adding && (
          <form onSubmit={schedule} className="grid gap-3 rounded-lg border p-3 sm:grid-cols-2">
            <div className="grid gap-1.5">
              <Label htmlFor="iv-kind">Type</Label>
              <select id="iv-kind" name="kind" defaultValue="technical" className={nativeSelectClass}>
                {KINDS.map((k) => (
                  <option key={k} value={k} className="capitalize">
                    {k}
                  </option>
                ))}
              </select>
            </div>
            <Field label="When" name="when" type="datetime-local" required />
            <Field
              label="Duration (min)"
              name="duration"
              type="number"
              min={15}
              max={480}
              defaultValue={45}
            />
            <Field label="Location or link" name="where" placeholder="https://meet…" />
            <Button type="submit" disabled={pending} className="w-fit">
              Schedule interview
            </Button>
          </form>
        )}
        {interviews.length === 0 ? (
          <p className="text-sm text-muted-foreground">No interviews yet.</p>
        ) : (
          <ul className="grid gap-3">
            {interviews.map((iv) => (
              <li key={iv.id} className="grid gap-2 rounded-lg border p-3 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium capitalize">
                    Round {iv.round} · {iv.kind}
                  </span>
                  <Badge variant="outline" className="capitalize">
                    {iv.status.replace("_", " ")}
                  </Badge>
                  {iv.outcome !== "pending" && <Badge className="capitalize">{iv.outcome}</Badge>}
                  <span className="text-muted-foreground">
                    {dateTimeFmt.format(new Date(iv.scheduled_at))} · {iv.duration_min} min
                  </span>
                </div>
                {iv.feedback && <p className="whitespace-pre-line">{iv.feedback}</p>}
                {iv.status === "scheduled" && (
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={pending}
                      onClick={() =>
                        update(iv.id, { status: "completed", outcome: "pass" }, "Marked as passed")
                      }
                    >
                      Passed
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={pending}
                      onClick={() =>
                        update(iv.id, { status: "completed", outcome: "fail" }, "Marked as not passed")
                      }
                    >
                      Not passed
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={pending}
                      onClick={() => update(iv.id, { status: "cancelled" }, "Interview cancelled")}
                    >
                      Cancel
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
