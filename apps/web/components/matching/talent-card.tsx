import Link from "next/link";
import { UserRoundIcon } from "lucide-react";

import { MatchBadge, SkillChips } from "@/components/matching/match-explanation";
import { Card, CardContent } from "@/components/ui/card";
import type { TalentCard as TalentCardT } from "@/lib/api/types";
import { SENIORITY, WORK_MODES, labelOf } from "@/lib/labels";

export function TalentCardView({
  card,
  href,
  children,
}: {
  card: TalentCardT;
  href: string;
  children?: React.ReactNode;
}) {
  const roles = card.recent_roles.slice(0, 2);
  return (
    <Card className="relative hover:-translate-y-0.5 hover:ring-brand/60">
      <CardContent className="grid gap-2">
        <div className="flex flex-wrap items-start gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-muted">
            <UserRoundIcon className="size-4 text-muted-foreground" />
          </span>
          <div className="min-w-0 flex-1">
            <Link
              href={href}
              className="font-medium underline-offset-4 after:absolute after:inset-0 hover:underline"
            >
              {card.title ?? "Candidate"}
            </Link>
            <p className="text-sm text-muted-foreground">
              {[
                card.seniority && labelOf(SENIORITY, card.seniority),
                `${card.total_years} yrs experience`,
                card.country,
                card.work_modes.map((m) => labelOf(WORK_MODES, m)).join(" / "),
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          {card.match && <MatchBadge score={card.match.score} band={card.match.band} />}
        </div>
        {card.top_skills.length > 0 && <SkillChips skills={card.top_skills.slice(0, 6)} />}
        {roles.length > 0 && (
          <p className="text-xs text-muted-foreground">
            {roles
              .map((r) => `${r.title}${r.industry ? ` (${r.industry})` : ""}, ${r.years} yrs`)
              .join(" · ")}
          </p>
        )}
        {children && <div className="relative z-10">{children}</div>}
      </CardContent>
    </Card>
  );
}
