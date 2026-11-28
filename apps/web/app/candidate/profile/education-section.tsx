"use client";

import { GraduationCapIcon, PencilIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";

import { Field } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api } from "@/lib/api/client";
import type { EducationIn, EducationOut } from "@/lib/api/types";
import { formatPeriod } from "@/lib/labels";
import { useAction } from "@/lib/use-action";

export function EducationSection({ items }: { items: EducationOut[] }) {
  const [editing, setEditing] = useState<EducationOut | "new" | null>(null);
  const { run, pending } = useAction();
  const item = editing && editing !== "new" ? editing : null;

  async function remove(row: EducationOut) {
    if (!window.confirm(`Delete ${row.institution}?`)) return;
    await run(
      () =>
        api.DELETE("/api/v1/candidates/me/educations/{education_id}", {
          params: { path: { education_id: row.id } },
        }),
      { success: "Education removed" },
    );
  }

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const opt = (k: string) => String(f.get(k) ?? "").trim() || null;
    const body: EducationIn = {
      institution: String(f.get("institution")),
      degree: opt("degree"),
      field_of_study: opt("field_of_study"),
      start_date: opt("start_date"),
      end_date: opt("end_date"),
    };
    const ok = await run(
      () =>
        item
          ? api.PUT("/api/v1/candidates/me/educations/{education_id}", {
              params: { path: { education_id: item.id } },
              body,
            })
          : api.POST("/api/v1/candidates/me/educations", { body }),
      { success: "Education saved" },
    );
    if (ok) setEditing(null);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Education</CardTitle>
        <CardAction>
          <Button variant="outline" size="sm" aria-label="Add education" onClick={() => setEditing("new")}>
            <PlusIcon /> Add
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent>
        {items.length === 0 ? (
          <p className="text-sm text-muted-foreground">No education added.</p>
        ) : (
          <ul className="grid gap-4">
            {items.map((row) => (
              <li key={row.id} className="flex gap-3">
                <span className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-lg border">
                  <GraduationCapIcon className="size-4" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{row.institution}</p>
                  <p className="text-sm text-muted-foreground">
                    {[row.degree, row.field_of_study].filter(Boolean).join(", ")}
                    {row.start_date || row.end_date ? ` · ${formatPeriod(row.start_date, row.end_date)}` : ""}
                  </p>
                </div>
                <div className="flex shrink-0 gap-1">
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Edit ${row.institution}`}
                    onClick={() => setEditing(row)}
                  >
                    <PencilIcon />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Delete ${row.institution}`}
                    onClick={() => remove(row)}
                  >
                    <Trash2Icon />
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>{item ? "Edit education" : "Add education"}</DialogTitle>
          </DialogHeader>
          <form key={item?.id ?? "new"} onSubmit={onSubmit} className="grid gap-3">
            <Field label="Institution" name="institution" defaultValue={item?.institution} required />
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Degree" name="degree" defaultValue={item?.degree ?? ""} />
              <Field label="Field of study" name="field_of_study" defaultValue={item?.field_of_study ?? ""} />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Start date" name="start_date" type="date" defaultValue={item?.start_date ?? ""} />
              <Field label="End date" name="end_date" type="date" defaultValue={item?.end_date ?? ""} />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setEditing(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={pending}>
                {pending ? "Saving…" : "Save"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
