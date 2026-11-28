"use client";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/client";
import type { ConsentOut } from "@/lib/api/types";
import { useAction } from "@/lib/use-action";

const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });

const TOGGLEABLE = [
  {
    type: "ai_processing" as const,
    title: "AI processing",
    body: "Lets CareerPilot send your resume and profile text to our AI provider (OpenAI) to parse your resume, power recommendations and the career assistant. Without it you can still fill in your profile by hand.",
  },
  {
    type: "discoverability" as const,
    title: "Discoverable by companies",
    body: "Lets recruiters find an anonymised summary of your profile. Withdrawing it makes your profile private.",
  },
];

export function ConsentsCard({ consents }: { consents: ConsentOut[] }) {
  const { run, pending } = useAction();
  const byType = new Map(consents.map((c) => [c.consent_type, c]));

  return (
    <Card>
      <CardHeader>
        <CardTitle>Consents</CardTitle>
        <CardDescription>Every change is recorded with a date and policy version.</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="divide-y">
          {TOGGLEABLE.map(({ type, title, body }) => {
            const current = byType.get(type);
            const granted = current?.granted ?? false;
            return (
              <li key={type} className="flex flex-wrap items-start gap-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{title}</p>
                  <p className="text-sm text-muted-foreground">{body}</p>
                  {current && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {granted ? "Granted" : "Withdrawn"} {dateFmt.format(new Date(current.created_at))}
                    </p>
                  )}
                </div>
                <Button
                  variant={granted ? "outline" : "default"}
                  size="sm"
                  disabled={pending}
                  onClick={() =>
                    run(
                      () =>
                        api.POST("/api/v1/candidates/me/consents", {
                          body: { consent_type: type, granted: !granted },
                        }),
                      { success: granted ? "Consent withdrawn" : "Consent granted" },
                    )
                  }
                >
                  {granted ? "Withdraw" : "Grant"}
                </Button>
              </li>
            );
          })}
          {["terms", "privacy"].map((t) => {
            const c = byType.get(t as ConsentOut["consent_type"]);
            return (
              <li key={t} className="flex items-center justify-between py-3 text-sm">
                <span className="capitalize">{t === "terms" ? "Terms of Service" : "Privacy Policy"}</span>
                <span className="text-muted-foreground">
                  {c ? `Accepted ${dateFmt.format(new Date(c.created_at))} (v${c.version})` : "Not accepted"}
                </span>
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}
