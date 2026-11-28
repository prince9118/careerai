import { Badge } from "@/components/ui/badge";

const STYLES: Record<
  string,
  { label: string; variant: "default" | "secondary" | "outline" | "destructive" }
> = {
  draft: { label: "Draft", variant: "outline" },
  published: { label: "Published", variant: "default" },
  closed: { label: "Closed", variant: "secondary" },
  archived: { label: "Archived", variant: "secondary" },
};

export function JobStatusBadge({ status }: { status: string }) {
  const s = STYLES[status] ?? { label: status, variant: "outline" as const };
  return <Badge variant={s.variant}>{s.label}</Badge>;
}
