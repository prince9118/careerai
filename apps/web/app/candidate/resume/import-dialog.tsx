"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/badge";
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
import type { ParsedResume, ResumeOut } from "@/lib/api/types";
import { formatPeriod } from "@/lib/labels";
import { useAction } from "@/lib/use-action";

type Section = "profile" | "experiences" | "educations" | "skills";

export function ImportDialog({ resume, onClose }: { resume: ResumeOut | null; onClose: () => void }) {
  const { run, pending } = useAction();
  const [sections, setSections] = useState<Section[]>(["profile", "experiences", "educations", "skills"]);
  const [overwrite, setOverwrite] = useState(false);
  const parsed = (resume?.parsed_data ?? {}) as ParsedResume;

  function toggle(s: Section) {
    setSections(sections.includes(s) ? sections.filter((x) => x !== s) : [...sections, s]);
  }

  async function apply() {
    if (!resume) return;
    let summary = "";
    const ok = await run(async () => {
      const res = await api.POST("/api/v1/candidates/me/resumes/{resume_id}/apply", {
        params: { path: { resume_id: resume.id } },
        body: { sections, overwrite_profile: overwrite },
      });
      if (res.data) {
        const d = res.data;
        summary = `Imported ${d.experiences_added} roles, ${d.educations_added} education entries and ${d.skills_added} skills`;
      }
      return res;
    });
    if (ok) {
      const { toast } = await import("sonner");
      toast.success(summary || "Profile updated");
      onClose();
    }
  }

  const sectionBox = (s: Section, title: string, count: number | null, children: React.ReactNode) => (
    <section className="grid gap-2 rounded-lg border p-3">
      <label className="flex items-center gap-2 font-medium">
        <input
          type="checkbox"
          checked={sections.includes(s)}
          onChange={() => toggle(s)}
          className="size-4 accent-primary"
        />
        {title}
        {count !== null && <Badge variant="secondary">{count}</Badge>}
      </label>
      <div className="text-sm text-muted-foreground">{children}</div>
    </section>
  );

  return (
    <Dialog open={resume !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Review what we found</DialogTitle>
          <DialogDescription>
            Nothing changes until you import. Roles, education and skills are added to what you already have,
            never replaced.
            {parsed._provider === "offline" && " Read with our basic on-server parser."}
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-3">
          {sectionBox(
            "profile",
            "Profile basics",
            null,
            <dl className="grid grid-cols-[7rem_1fr] gap-x-3 gap-y-1">
              {(
                [
                  ["Headline", parsed.headline],
                  ["Summary", parsed.summary],
                  ["Phone", parsed.phone],
                  ["Seniority", parsed.seniority],
                ] as const
              )
                .filter(([, v]) => v)
                .map(([k, v]) => (
                  <div key={k} className="contents">
                    <dt className="font-medium text-foreground">{k}</dt>
                    <dd className="line-clamp-3">{v}</dd>
                  </div>
                ))}
            </dl>,
          )}
          {sections.includes("profile") && (
            <label className="-mt-1 flex items-center gap-2 pl-3 text-sm">
              <input
                type="checkbox"
                checked={overwrite}
                onChange={(e) => setOverwrite(e.target.checked)}
                className="size-4 accent-primary"
              />
              Replace basics I&apos;ve already filled in
            </label>
          )}
          {sectionBox(
            "experiences",
            "Experience",
            parsed.experiences?.length ?? 0,
            <ul className="grid gap-1">
              {(parsed.experiences ?? []).map((e, i) => (
                <li key={i}>
                  <span className="text-foreground">{e.title}</span> · {e.company_name} ·{" "}
                  {formatPeriod(e.start_date, e.end_date, e.is_current)}
                </li>
              ))}
            </ul>,
          )}
          {sectionBox(
            "educations",
            "Education",
            parsed.educations?.length ?? 0,
            <ul className="grid gap-1">
              {(parsed.educations ?? []).map((e, i) => (
                <li key={i}>
                  <span className="text-foreground">{e.institution}</span>
                  {e.degree ? ` · ${e.degree}` : ""}
                </li>
              ))}
            </ul>,
          )}
          {sectionBox(
            "skills",
            "Skills",
            parsed.skills?.length ?? 0,
            <div className="flex flex-wrap gap-1">
              {(parsed.skills ?? []).map((s) => (
                <Badge key={s.name} variant="outline">
                  {s.name}
                </Badge>
              ))}
            </div>,
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={apply} disabled={pending || sections.length === 0}>
            {pending ? "Importing…" : "Import to profile"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
