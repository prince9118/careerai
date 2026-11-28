"use client";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/client";
import { useAction } from "@/lib/use-action";

type Grant = { id: string; company_name: string; source: string; granted_at: string };
const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });

export function AccessGrantsCard({ grants }: { grants: Grant[] }) {
  const { run, pending } = useAction();
  return (
    <Card>
      <CardHeader>
        <CardTitle>Companies with access to your profile</CardTitle>
        <CardDescription>
          Granted when you apply or accept a contact request. Revoking keeps only what you submitted with an
          application.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {grants.length === 0 ? (
          <p className="text-sm text-muted-foreground">No company can see your full profile.</p>
        ) : (
          <ul className="divide-y rounded-lg border">
            {grants.map((g) => (
              <li key={g.id} className="flex flex-wrap items-center gap-3 px-3 py-2 text-sm">
                <span className="flex-1 font-medium">{g.company_name}</span>
                <span className="text-xs text-muted-foreground">
                  {g.source === "application" ? "You applied" : "You accepted a request"} ·{" "}
                  {dateFmt.format(new Date(g.granted_at))}
                </span>
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={pending}
                  onClick={() =>
                    run(
                      () =>
                        api.DELETE("/api/v1/candidates/me/access-grants/{grant_id}", {
                          params: { path: { grant_id: g.id } },
                        }),
                      { success: `${g.company_name}'s access revoked` },
                    )
                  }
                >
                  Revoke
                </Button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
