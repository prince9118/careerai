"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/client";
import { useAction } from "@/lib/use-action";

type Note = { id: string; body: string; author_name?: string | null; created_at: string };
const dateTimeFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function NotesCard({ applicationId, notes }: { applicationId: string; notes: Note[] }) {
  const [body, setBody] = useState("");
  const { run, pending } = useAction();

  async function add() {
    const ok = await run(
      () =>
        api.POST("/api/v1/company/applications/{application_id}/notes", {
          params: { path: { application_id: applicationId } },
          body: { body: body.trim() },
        }),
      { success: "Note added" },
    );
    if (ok) setBody("");
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Team notes</CardTitle>
        <CardDescription>Visible to your company only. Candidates never see notes.</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        <textarea
          aria-label="New note"
          rows={3}
          maxLength={5000}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          placeholder="Share feedback with your team…"
          className="w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
        />
        <Button size="sm" className="w-fit" disabled={pending || !body.trim()} onClick={add}>
          Add note
        </Button>
        <ul className="grid gap-3">
          {notes.map((n) => (
            <li key={n.id} className="text-sm">
              <p className="whitespace-pre-line">{n.body}</p>
              <p className="text-xs text-muted-foreground">
                {n.author_name ?? "Former member"} · {dateTimeFmt.format(new Date(n.created_at))}
              </p>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
