"use client";

import { CheckIcon, CopyIcon, SparklesIcon, TriangleAlertIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ChangeReview } from "@/components/ai/change-review";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemMessage } from "@/lib/api/types";

type S = components["schemas"];
type Explanation = S["ExplanationOut"];
type Tailoring = S["TailoringOut"];
type Brief = S["BriefOut"];
type Questions = S["QuestionsOut"];

/** Runs an AI call: pending flag, error toast, returns the data or null. */
function useAiCall<T>() {
  const [pending, setPending] = useState(false);
  const [data, setData] = useState<T | null>(null);
  async function call(fn: () => Promise<{ data?: T; error?: unknown }>): Promise<T | null> {
    setPending(true);
    try {
      const { data, error } = await fn();
      if (error || !data) {
        toast.error(problemMessage(error));
        return null;
      }
      setData(data);
      return data;
    } finally {
      setPending(false);
    }
  }
  return { pending, data, call };
}

/** Says where a result came from, so nobody mistakes a template for model output. */
export function ProviderNote({
  provider,
  audience,
}: {
  provider: string;
  audience: "candidate" | "company";
}) {
  if (provider !== "offline") {
    return (
      <p className="flex items-center gap-1 text-xs text-muted-foreground">
        <SparklesIcon className="size-3" /> Written by AI from your data. Check it before you use it.
      </p>
    );
  }
  return (
    <p className="text-xs text-muted-foreground">
      {audience === "candidate"
        ? "Template version. Allow AI processing in Settings for a tailored, AI-written version."
        : "Template version, built from the match data."}
    </p>
  );
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <Button
      size="sm"
      variant="outline"
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setDone(true);
        setTimeout(() => setDone(false), 1500);
      }}
    >
      {done ? <CheckIcon /> : <CopyIcon />} {done ? "Copied" : "Copy"}
    </Button>
  );
}

function Warnings({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <ul className="grid gap-1 rounded-lg bg-muted/60 p-2.5 text-xs">
      {items.map((w) => (
        <li key={w} className="flex gap-1.5">
          <TriangleAlertIcon className="mt-0.5 size-3 shrink-0" /> {w}
        </li>
      ))}
    </ul>
  );
}

function BulletList({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div className="grid gap-1">
      <p className="text-xs font-medium text-muted-foreground">{title}</p>
      <ul className="grid list-disc gap-0.5 pl-4 text-sm">
        {items.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ul>
    </div>
  );
}

// ------------------------------------------------------------------ explanations

export function AiExplanation(
  props: { jobId: string } & ({ audience: "candidate" } | { audience: "company"; candidateId: string }),
) {
  const { pending, data, call } = useAiCall<Explanation>();
  const load = () =>
    call(() =>
      props.audience === "candidate"
        ? api.POST("/api/v1/candidates/me/jobs/{job_id}/match-explanation", {
            params: { path: { job_id: props.jobId } },
          })
        : api.POST("/api/v1/company/jobs/{job_id}/candidates/{candidate_id}/match-explanation", {
            params: { path: { job_id: props.jobId, candidate_id: props.candidateId } },
          }),
    );
  if (!data) {
    return (
      <Button size="sm" variant="outline" onClick={load} disabled={pending} className="w-fit">
        <SparklesIcon /> {pending ? "Explaining…" : "Explain in plain words"}
      </Button>
    );
  }
  return (
    <div className="grid gap-2 rounded-lg border p-3" aria-live="polite">
      <p className="text-sm">{data.summary}</p>
      <BulletList title="Strengths" items={data.strengths ?? []} />
      <BulletList title="Concerns" items={data.concerns ?? []} />
      <ProviderNote provider={data.provider} audience={props.audience} />
    </div>
  );
}

// ------------------------------------------------------------------ candidate writing

export function useApplicationNoteDraft(jobId: string) {
  const { pending, call } = useAiCall<S["DraftOut"]>();
  const draft = () =>
    call(() =>
      api.POST("/api/v1/candidates/me/jobs/{job_id}/draft", {
        params: { path: { job_id: jobId } },
        body: { kind: "application_note" },
      }),
    );
  return { draft, pending };
}

export function WritingTools({ jobId }: { jobId: string }) {
  const letter = useAiCall<S["DraftOut"]>();
  const tailoring = useAiCall<Tailoring>();
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <SparklesIcon className="size-4" /> Writing help
        </CardTitle>
        <CardDescription>Drafts from your real profile. Nothing is sent until you apply.</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 text-sm">
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant="outline"
            disabled={letter.pending}
            onClick={() =>
              letter.call(() =>
                api.POST("/api/v1/candidates/me/jobs/{job_id}/draft", {
                  params: { path: { job_id: jobId } },
                  body: { kind: "cover_letter" },
                }),
              )
            }
          >
            {letter.pending ? "Drafting…" : "Draft a cover letter"}
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={tailoring.pending}
            onClick={() =>
              tailoring.call(() =>
                api.POST("/api/v1/candidates/me/jobs/{job_id}/resume-tailoring", {
                  params: { path: { job_id: jobId } },
                }),
              )
            }
          >
            {tailoring.pending ? "Reviewing…" : "Tailor my resume"}
          </Button>
        </div>

        {letter.data && (
          <section className="grid gap-2" aria-label="Cover letter draft">
            <div className="flex items-center justify-between gap-2">
              <p className="font-medium">Cover letter draft</p>
              <CopyButton text={letter.data.text} />
            </div>
            <p className="rounded-lg border p-3 whitespace-pre-line">{letter.data.text}</p>
            <Warnings items={letter.data.warnings ?? []} />
            <ProviderNote provider={letter.data.provider} audience="candidate" />
          </section>
        )}

        {tailoring.data && <ChangeReview changes={tailoring.data.changes ?? []} />}

        {tailoring.data && (
          <section className="grid gap-3" aria-label="Resume suggestions">
            <p className="font-medium">More suggestions</p>
            {tailoring.data.suggestions.length > 0 ? (
              <ol className="grid list-decimal gap-2 pl-4">
                {tailoring.data.suggestions.map((s, i) => (
                  <li key={i}>
                    <span className="capitalize text-muted-foreground">{s.section}: </span>
                    {s.suggestion}
                    {s.reason && <span className="block text-xs text-muted-foreground">{s.reason}</span>}
                  </li>
                ))}
              </ol>
            ) : (
              <p className="text-muted-foreground">Your resume already lines up well with this job.</p>
            )}
            {tailoring.data.emphasize_skills.length > 0 && (
              <div className="grid gap-1">
                <p className="text-xs font-medium text-muted-foreground">Lead with</p>
                <div className="flex flex-wrap gap-1">
                  {tailoring.data.emphasize_skills.map((s) => (
                    <Badge key={s}>{s}</Badge>
                  ))}
                </div>
              </div>
            )}
            {tailoring.data.gaps_to_address.length > 0 && (
              <div className="grid gap-1">
                <p className="text-xs font-medium text-muted-foreground">Not on your profile</p>
                <div className="flex flex-wrap gap-1">
                  {tailoring.data.gaps_to_address.map((s) => (
                    <Badge key={s} variant="outline">
                      {s}
                    </Badge>
                  ))}
                </div>
              </div>
            )}
            <ProviderNote provider={tailoring.data.provider} audience="candidate" />
          </section>
        )}
      </CardContent>
    </Card>
  );
}

// ------------------------------------------------------------------ recruiter writing

export function ApplicationAiCard({ applicationId }: { applicationId: string }) {
  const brief = useAiCall<Brief>();
  const questions = useAiCall<Questions>();
  const path = { params: { path: { application_id: applicationId } } };
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <SparklesIcon className="size-4" /> AI assist
        </CardTitle>
        <CardDescription>Evidence from the application, not a hiring decision.</CardDescription>
        <CardAction className="flex gap-2">
          <Button
            size="sm"
            variant="outline"
            disabled={brief.pending}
            onClick={() =>
              brief.call(() => api.POST("/api/v1/company/applications/{application_id}/ai-brief", path))
            }
          >
            {brief.pending ? "Summarising…" : "Summarise"}
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={questions.pending}
            onClick={() =>
              questions.call(() =>
                api.POST("/api/v1/company/applications/{application_id}/interview-questions", path),
              )
            }
          >
            {questions.pending ? "Preparing…" : "Interview questions"}
          </Button>
        </CardAction>
      </CardHeader>
      {(brief.data || questions.data) && (
        <CardContent className="grid gap-4 text-sm" aria-live="polite">
          {brief.data && (
            <section className="grid gap-2" aria-label="Application summary">
              <p>{brief.data.summary}</p>
              <BulletList title="Strengths" items={brief.data.strengths ?? []} />
              <BulletList title="Concerns" items={brief.data.concerns ?? []} />
              <ProviderNote provider={brief.data.provider} audience="company" />
            </section>
          )}
          {questions.data && (
            <section className="grid gap-2" aria-label="Interview questions">
              <p className="font-medium">Interview questions</p>
              <ol className="grid list-decimal gap-2 pl-4">
                {questions.data.questions.map((q, i) => (
                  <li key={i}>
                    {q.question}
                    <span className="block text-xs text-muted-foreground">
                      <span className="capitalize">{q.kind}</span>
                      {q.skill ? ` · ${q.skill}` : ""}
                      {q.purpose ? ` · ${q.purpose}` : ""}
                    </span>
                  </li>
                ))}
              </ol>
              <ProviderNote provider={questions.data.provider} audience="company" />
            </section>
          )}
        </CardContent>
      )}
    </Card>
  );
}

export function useOutreachDraft(candidateId: string) {
  const { pending, call } = useAiCall<S["OutreachOut"]>();
  const draft = (jobId: string) =>
    call(() =>
      api.POST("/api/v1/company/candidates/{candidate_id}/outreach-draft", {
        params: { path: { candidate_id: candidateId } },
        body: { job_id: jobId },
      }),
    );
  return { draft, pending };
}
