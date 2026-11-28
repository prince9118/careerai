import { Badge } from "@/components/ui/badge";

export const STAGES = [
  { value: "applied", label: "Applied" },
  { value: "screening", label: "Screening" },
  { value: "shortlisted", label: "Shortlisted" },
  { value: "interviewing", label: "Interviewing" },
  { value: "offer", label: "Offer" },
  { value: "hired", label: "Hired" },
  { value: "rejected", label: "Rejected" },
  { value: "withdrawn", label: "Withdrawn" },
] as const;

export const CANDIDATE_STATUS: Record<string, string> = {
  submitted: "Submitted",
  in_review: "In review",
  interviewing: "Interviewing",
  offer: "Offer",
  hired: "Hired",
  not_selected: "Not selected",
  withdrawn: "Withdrawn",
};

export const REJECTION_REASONS = [
  { value: "skills", label: "Skills" },
  { value: "experience", label: "Experience" },
  { value: "location", label: "Location" },
  { value: "compensation", label: "Compensation" },
  { value: "position_filled", label: "Position filled" },
  { value: "other", label: "Other" },
] as const;

export function stageLabel(stage: string): string {
  return STAGES.find((s) => s.value === stage)?.label ?? stage;
}

export function StageBadge({ stage }: { stage: string }) {
  const variant =
    stage === "hired" || stage === "offer"
      ? "default"
      : stage === "rejected" || stage === "withdrawn"
        ? "secondary"
        : "outline";
  return <Badge variant={variant}>{stageLabel(stage)}</Badge>;
}

export function StatusBadge({ status }: { status: string }) {
  const variant =
    status === "hired" || status === "offer"
      ? "default"
      : status === "not_selected" || status === "withdrawn"
        ? "secondary"
        : "outline";
  return <Badge variant={variant}>{CANDIDATE_STATUS[status] ?? status}</Badge>;
}
