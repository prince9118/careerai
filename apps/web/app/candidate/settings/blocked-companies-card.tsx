"use client";

import { BanIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api/client";
import type { BlockedCompany } from "@/lib/api/types";
import { useAction } from "@/lib/use-action";

export function BlockedCompaniesCard({ blocks }: { blocks: BlockedCompany[] }) {
  const { run, pending } = useAction();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const raw = String(new FormData(form).get("company") ?? "").trim();
    // Accept a slug or a full company URL (…/companies/acme).
    const slug = raw.split("/").filter(Boolean).pop()?.toLowerCase() ?? "";
    if (!slug) return;
    const ok = await run(
      () => api.POST("/api/v1/candidates/me/blocked-companies", { body: { company_slug: slug } }),
      { success: "Company blocked" },
    );
    if (ok) form.reset();
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Blocked companies</CardTitle>
        <CardDescription>
          Blocked companies never see you in search or recommendations, for example your current employer.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-2">
          <div className="grid min-w-60 flex-1 gap-1.5">
            <Label htmlFor="block-company">Company page link or ID</Label>
            <Input id="block-company" name="company" placeholder="acme-corp" required />
          </div>
          <Button type="submit" disabled={pending} variant="outline">
            <BanIcon /> Block
          </Button>
        </form>
        {blocks.length > 0 && (
          <ul className="divide-y rounded-lg border">
            {blocks.map((b) => (
              <li key={b.company_id} className="flex items-center justify-between px-3 py-2 text-sm">
                <span>{b.name}</span>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    run(
                      () =>
                        api.DELETE("/api/v1/candidates/me/blocked-companies/{company_id}", {
                          params: { path: { company_id: b.company_id } },
                        }),
                      { success: `${b.name} unblocked` },
                    )
                  }
                >
                  Unblock
                </Button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
