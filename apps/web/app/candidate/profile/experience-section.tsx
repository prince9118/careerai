"use client";

import { BriefcaseIcon, PencilIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";

import { TextAreaField } from "@/components/controls";
import { Field } from "@/components/forms";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api } from "@/lib/api/client";
import type { ExperienceIn, ExperienceOut } from "@/lib/api/types";
import { formatPeriod } from "@/lib/labels";
import { useAction } from "@/lib/use-action";

export function ExperienceSection({ items }: { items: ExperienceOut[] }) {
  const [editing, setEditing] = useState<ExperienceOut | "new" | null>(null);
  const { run } = useAction();

  async function remove(item: ExperienceOut) {
    if (!window.confirm(`Delete "${item.title}" at ${item.company_name}?`)) return;
    await run(
      () =>
        api.DELETE("/api/v1/candidates/me/experiences/{experience_id}", {
          params: { path: { experience_id: item.id } },
        }),
      { success: "Experience removed" },
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Experience</CardTitle>
        <CardAction>
          <Button variant="outline" size="sm" aria-label="Add experience" onClick={() => setEditing("new")}>
            <PlusIcon /> Add
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent>
        {items.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No experience yet. Add roles manually or import them from your resume.
          </p>
        ) : (
          <ul className="grid gap-4">
            {items.map((item) => (
              <li key={item.id} className="flex gap-3">
                <span className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-lg border">
                  <BriefcaseIcon className="size-4" />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-medium">{item.title}</p>
                    {item.source === "resume" && <Badge variant="outline">From resume</Badge>}
                  </div>
                  <p className="text-sm text-muted-foreground">
                    {item.company_name}
                    {item.location ? ` · ${item.location}` : ""} ·{" "}
                    {formatPeriod(item.start_date, item.end_date, item.is_current)}
                  </p>
                  {item.description && (
                    <p className="mt-1 line-clamp-3 text-sm whitespace-pre-line">{item.description}</p>
                  )}
                </div>
                <div className="flex shrink-0 gap-1">
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Edit ${item.title}`}
                    onClick={() => setEditing(item)}
                  >
                    <PencilIcon />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Delete ${item.title}`}
                    onClick={() => remove(item)}
                  >
                    <Trash2Icon />
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
      <ExperienceDialog editing={editing} onClose={() => setEditing(null)} />
    </Card>
  );
}

function ExperienceDialog({
  editing,
  onClose,
}: {
  editing: ExperienceOut | "new" | null;
  onClose: () => void;
}) {
  const { run, pending } = useAction();
  const item = editing && editing !== "new" ? editing : null;
  const [current, setCurrent] = useState(false);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const opt = (k: string) => String(f.get(k) ?? "").trim() || null;
    const isCurrent = f.get("is_current") === "on";
    const body: ExperienceIn = {
      title: String(f.get("title")),
      company_name: String(f.get("company_name")),
      company_industry: opt("company_industry"),
      location: opt("location"),
      start_date: String(f.get("start_date")),
      end_date: isCurrent ? null : opt("end_date"),
      is_current: isCurrent,
      description: opt("description"),
    };
    const ok = await run(
      () =>
        item
          ? api.PUT("/api/v1/candidates/me/experiences/{experience_id}", {
              params: { path: { experience_id: item.id } },
              body,
            })
          : api.POST("/api/v1/candidates/me/experiences", { body }),
      { success: item ? "Experience updated" : "Experience added" },
    );
    if (ok) onClose();
  }

  return (
    <Dialog
      open={editing !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
        else setCurrent(item?.is_current ?? false);
      }}
    >
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{item ? "Edit experience" : "Add experience"}</DialogTitle>
        </DialogHeader>
        <form key={item?.id ?? "new"} onSubmit={onSubmit} className="grid gap-3">
          <Field label="Title" name="title" defaultValue={item?.title} required />
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Company" name="company_name" defaultValue={item?.company_name} required />
            <Field label="Industry" name="company_industry" defaultValue={item?.company_industry ?? ""} />
          </div>
          <Field label="Location" name="location" defaultValue={item?.location ?? ""} />
          <div className="grid gap-3 sm:grid-cols-2">
            <Field
              label="Start date"
              name="start_date"
              type="date"
              defaultValue={item?.start_date}
              required
            />
            <Field
              label="End date"
              name="end_date"
              type="date"
              defaultValue={item?.end_date ?? ""}
              disabled={current}
            />
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              name="is_current"
              defaultChecked={item?.is_current}
              onChange={(e) => setCurrent(e.target.checked)}
              className="size-4 accent-primary"
            />
            I currently work here
          </label>
          <TextAreaField
            label="Description"
            name="description"
            defaultValue={item?.description ?? ""}
            rows={5}
          />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={pending}>
              {pending ? "Saving…" : "Save"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
