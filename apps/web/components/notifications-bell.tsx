"use client";

import { BellIcon } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { api } from "@/lib/api/client";

type Note = {
  id: string;
  type: string;
  payload: Record<string, unknown>;
  read_at?: string | null;
  created_at: string;
};

function describe(n: Note): string {
  const p = n.payload as Record<string, string>;
  switch (n.type) {
    case "application.received":
      return `${p.candidate_name} applied to ${p.job_title}`;
    case "application.withdrawn":
      return `${p.candidate_name} withdrew an application`;
    case "application.status_changed":
      return `Your application for ${p.job_title} is now: ${String(p.status).replace("_", " ")}`;
    case "interview.scheduled":
      return `Interview scheduled for ${p.job_title}`;
    case "contact_request.received":
      return `${p.company_name} would like to connect`;
    case "contact_request.accepted":
      return `${p.candidate_name} accepted your request`;
    default:
      return n.type;
  }
}

const ago = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
function when(iso: string): string {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 60) return ago.format(-mins, "minute");
  if (mins < 1440) return ago.format(-Math.round(mins / 60), "hour");
  return ago.format(-Math.round(mins / 1440), "day");
}

function hrefFor(portal: "candidate" | "company", n: Note): string | null {
  const p = n.payload as Record<string, string>;
  if (portal === "company") {
    if (p.application_id) return `/company/applications/${p.application_id}`;
    if (p.candidate_id) return `/company/candidates/${p.candidate_id}`;
    return null;
  }
  return n.type.startsWith("contact_request") || p.application_id ? "/candidate/applications" : null;
}

export function NotificationsBell({ portal }: { portal: "candidate" | "company" }) {
  const href = (n: Note) => hrefFor(portal, n);
  const [items, setItems] = useState<Note[]>([]);

  const load = useCallback(async () => {
    const { data } = await api.GET("/api/v1/notifications", { params: { query: { limit: 15 } } });
    if (data) setItems(data as Note[]);
  }, []);

  useEffect(() => {
    // Fetching on mount and on an interval is a subscription to external data.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
    const t = setInterval(load, 60_000);
    return () => clearInterval(t);
  }, [load]);

  const unread = items.filter((n) => !n.read_at).length;

  async function markAll() {
    await api.POST("/api/v1/notifications/read", { body: { all: true } });
    void load();
  }

  return (
    <DropdownMenu onOpenChange={(open) => open && void load()}>
      <DropdownMenuTrigger
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        className="relative flex size-8 items-center justify-center rounded-full outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <BellIcon className="size-4" />
        {unread > 0 && (
          <span className="absolute -top-0.5 -right-0.5 flex min-w-4 items-center justify-center rounded-full bg-brand px-1 text-[10px] font-semibold text-brand-foreground ring-2 ring-background">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="flex items-center justify-between">
            Notifications
            {unread > 0 && (
              <button
                type="button"
                onClick={markAll}
                className="text-xs font-normal underline-offset-4 hover:underline"
              >
                Mark all read
              </button>
            )}
          </DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        {items.length === 0 ? (
          <p className="px-2 py-4 text-center text-sm text-muted-foreground">You&apos;re all caught up.</p>
        ) : (
          items.map((n) => {
            const target = href(n);
            return (
              <DropdownMenuItem
                key={n.id}
                onClick={() => {
                  if (target) window.location.assign(target);
                }}
                className="grid gap-0.5"
              >
                <span className={n.read_at ? "text-muted-foreground" : "font-medium"}>{describe(n)}</span>
                <span className="text-xs text-muted-foreground">{when(n.created_at)}</span>
              </DropdownMenuItem>
            );
          })
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
