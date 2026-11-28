import { CheckCircle2Icon, CircleDashedIcon } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export type RoadmapItem = { title: string; body: string; done?: boolean };

export function Roadmap({
  title,
  description,
  items,
}: {
  title: string;
  description: string;
  items: RoadmapItem[];
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="grid gap-4 sm:grid-cols-2">
          {items.map((item) => (
            <li key={item.title} className="flex gap-3">
              {item.done ? (
                <CheckCircle2Icon
                  className="mt-0.5 size-4 shrink-0 text-emerald-600"
                  aria-label="Available"
                />
              ) : (
                <CircleDashedIcon
                  className="mt-0.5 size-4 shrink-0 text-muted-foreground"
                  aria-label="Coming soon"
                />
              )}
              <div>
                <p className="text-sm font-medium">{item.title}</p>
                <p className="text-sm text-muted-foreground">{item.body}</p>
              </div>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
