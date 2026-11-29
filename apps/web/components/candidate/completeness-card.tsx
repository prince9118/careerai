import Link from "next/link";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { ProfileOut } from "@/lib/api/types";
import { COMPLETENESS_LABELS } from "@/lib/labels";

const LINKS: Record<string, string> = { resume: "/candidate/resume" };

export function CompletenessCard({ profile }: { profile: ProfileOut }) {
  const pct = profile.completeness;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Profile strength: {pct}%</CardTitle>
        <CardDescription>
          A complete profile gives you better matches and clearer explanations.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        <div
          className="h-2 w-full overflow-hidden rounded-full bg-muted"
          role="progressbar"
          aria-valuenow={pct}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label="Profile completeness"
        >
          <div
            className="h-full origin-left animate-grow rounded-full bg-brand shadow-glow-sm transition-all"
            style={{ width: `${pct}%` }}
          />
        </div>
        {profile.completeness_missing.length > 0 && (
          <ul className="flex flex-wrap gap-2 text-sm">
            {profile.completeness_missing.map((key) => (
              <li key={key}>
                {LINKS[key] ? (
                  <Link href={LINKS[key]} className="rounded-full border px-3 py-1 hover:bg-muted">
                    {COMPLETENESS_LABELS[key] ?? key}
                  </Link>
                ) : (
                  <span className="rounded-full border px-3 py-1 text-muted-foreground">
                    {COMPLETENESS_LABELS[key] ?? key}
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
