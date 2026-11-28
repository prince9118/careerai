"use client";

import {
  BotIcon,
  CheckIcon,
  Loader2Icon,
  PlusIcon,
  SendIcon,
  Trash2Icon,
  UserRoundIcon,
  XIcon,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { toast } from "sonner";

import { MatchBadge } from "@/components/matching/match-explanation";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/client";
import { problemMessage } from "@/lib/api/types";
import { cn } from "@/lib/utils";

type ChatCard = {
  type: "job" | "candidate" | "action";
  id: string;
  title?: string | null;
  company?: string;
  score?: number;
  band?: string;
  highlights?: string[];
  years?: number;
  skills?: string[];
  status?: string;
  details?: string[];
  tool?: string;
};
type Msg = { id: string; role: "user" | "assistant"; content: string; cards?: ChatCard[] | null };
type Conv = { id: string; title: string; updated_at: string };
type Memory = { id: string; content: string };

const TOOL_LABELS: Record<string, string> = {
  search_jobs: "Searching jobs",
  get_recommendations: "Finding your best matches",
  explain_match: "Explaining a match",
  skill_gap: "Analysing skill gaps",
  get_my_profile: "Reading your profile",
  list_my_applications: "Checking your applications",
  remember: "Saving to memory",
  update_preferences: "Preparing a preferences update",
  save_job: "Preparing to save a job",
  apply_to_job: "Preparing an application",
  list_my_jobs: "Reading your jobs",
  rank_candidates_for_job: "Ranking candidates",
  search_candidates: "Searching talent",
  get_candidate: "Reading a candidate profile",
  pipeline_stats: "Reading pipeline stats",
  list_applications: "Reading applications",
  draft_outreach: "Drafting outreach",
  send_contact_request: "Preparing a contact request",
  move_application_stage: "Preparing a stage change",
};

function csrf(): string {
  return (
    document.cookie
      .split("; ")
      .find((c) => c.startsWith("cp_csrf="))
      ?.slice(8) ?? ""
  );
}

export function AssistantChat({
  portal,
  initialConversations,
  suggestions,
}: {
  portal: "candidate" | "company";
  initialConversations: Conv[];
  suggestions: string[];
}) {
  const [convs, setConvs] = useState<Conv[]>(initialConversations);
  const [active, setActive] = useState<string | null>(initialConversations[0]?.id ?? null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [activity, setActivity] = useState<string | null>(null);
  const [memories, setMemories] = useState<Memory[]>([]);
  const endRef = useRef<HTMLDivElement>(null);

  async function loadMessages(id: string) {
    const { data } = await api.GET("/api/v1/assistant/conversations/{conversation_id}/messages", {
      params: { path: { conversation_id: id } },
    });
    setMessages((data ?? []) as Msg[]);
  }

  async function loadMemories() {
    const { data } = await api.GET("/api/v1/assistant/memories");
    setMemories((data ?? []) as Memory[]);
  }

  useEffect(() => {
    // Load the conversation's messages whenever the active conversation changes; ignore
    // late responses for a conversation the user has already switched away from.
    if (!active) return;
    let stale = false;
    api
      .GET("/api/v1/assistant/conversations/{conversation_id}/messages", {
        params: { path: { conversation_id: active } },
      })
      .then(({ data }) => {
        if (!stale) setMessages((data ?? []) as Msg[]);
      });
    return () => {
      stale = true;
    };
  }, [active]);

  useEffect(() => {
    api.GET("/api/v1/assistant/memories").then(({ data }) => setMemories((data ?? []) as Memory[]));
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, activity]);

  async function newConversation(): Promise<string | null> {
    const { data, error } = await api.POST("/api/v1/assistant/conversations");
    if (error || !data) {
      toast.error(problemMessage(error));
      return null;
    }
    setConvs([data as Conv, ...convs]);
    setActive(data.id);
    setMessages([]);
    return data.id;
  }

  async function send(text: string) {
    const content = text.trim();
    if (!content || busy) return;
    const convId = active ?? (await newConversation());
    if (!convId) return;
    setInput("");
    setBusy(true);
    const pendingId = `pending-${Date.now()}`;
    setMessages((m) => [
      ...m,
      { id: `u-${Date.now()}`, role: "user", content },
      { id: pendingId, role: "assistant", content: "", cards: [] },
    ]);
    try {
      const res = await fetch(`/api/v1/assistant/conversations/${convId}/messages`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf() },
        credentials: "same-origin",
        body: JSON.stringify({ content }),
      });
      if (!res.ok || !res.body) {
        const body = await res.json().catch(() => null);
        throw new Error(problemMessage(body, "The assistant is unavailable right now."));
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buffer.indexOf("\n\n")) >= 0) {
          const block = buffer.slice(0, idx);
          buffer = buffer.slice(idx + 2);
          const event = /^event: (.*)$/m.exec(block)?.[1];
          const data = JSON.parse(/^data: (.*)$/m.exec(block)?.[1] ?? "{}");
          if (event === "tool.started") setActivity(TOOL_LABELS[data.tool] ?? "Working");
          if (event === "message.delta")
            setMessages((m) =>
              m.map((x) => (x.id === pendingId ? { ...x, content: x.content + data.text } : x)),
            );
          if (event === "message.completed") {
            setActivity(null);
            setMessages((m) =>
              m.map((x) => (x.id === pendingId ? { ...x, id: data.message_id, cards: data.cards } : x)),
            );
          }
          if (event === "error") throw new Error(data.detail ?? "Something went wrong");
        }
      }
      const { data } = await api.GET("/api/v1/assistant/conversations");
      if (data) setConvs(data as Conv[]);
      void loadMemories();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Something went wrong");
      setMessages((m) => m.filter((x) => x.id !== pendingId || x.content));
    } finally {
      setBusy(false);
      setActivity(null);
    }
  }

  async function act(card: ChatCard, decision: "confirm" | "cancel") {
    const path = { params: { path: { action_id: card.id } } };
    const { data, error } =
      decision === "confirm"
        ? await api.POST("/api/v1/assistant/actions/{action_id}/confirm", path)
        : await api.POST("/api/v1/assistant/actions/{action_id}/cancel", path);
    if (error) {
      toast.error(problemMessage(error));
      if (active) void loadMessages(active);
      return;
    }
    toast.success(decision === "confirm" ? "Done" : "Cancelled");
    setMessages((m) =>
      m.map((x) => ({
        ...x,
        cards: x.cards?.map((c) => (c.id === card.id ? { ...c, status: data?.status ?? c.status } : c)),
      })),
    );
    if (active) void loadMessages(active);
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[14rem_1fr_16rem]">
      <aside className="grid content-start gap-2">
        <Button variant="outline" onClick={() => void newConversation()}>
          <PlusIcon /> New chat
        </Button>
        <nav aria-label="Conversations" className="grid gap-1">
          {convs.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => setActive(c.id)}
              aria-current={active === c.id ? "true" : undefined}
              className={cn(
                "truncate rounded-md px-2.5 py-1.5 text-left text-sm",
                active === c.id ? "bg-muted font-medium" : "text-muted-foreground hover:bg-muted/60",
              )}
            >
              {c.title}
            </button>
          ))}
        </nav>
      </aside>

      <Card className="min-h-[32rem]">
        <CardContent className="flex h-full flex-col gap-4">
          <div className="grid flex-1 content-start gap-4" aria-live="polite">
            {messages.length === 0 && (
              <div className="grid gap-3 py-8 text-center">
                <BotIcon className="mx-auto size-8 text-muted-foreground" />
                <p className="text-sm text-muted-foreground">
                  Ask me anything. I&apos;ll always ask you before changing something.
                </p>
                <div className="flex flex-wrap justify-center gap-2">
                  {suggestions.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => void send(s)}
                      className="rounded-full border px-3 py-1 text-sm hover:bg-muted"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m) => (
              <div key={m.id} className={cn("flex gap-3", m.role === "user" && "flex-row-reverse")}>
                <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-muted">
                  {m.role === "user" ? (
                    <UserRoundIcon className="size-3.5" />
                  ) : (
                    <BotIcon className="size-3.5" />
                  )}
                </span>
                <div className={cn("grid max-w-[85%] gap-2", m.role === "user" && "justify-items-end")}>
                  {m.content && (
                    <div
                      className={cn(
                        "rounded-2xl px-3.5 py-2 text-sm leading-relaxed [&_li]:ml-4 [&_ul]:list-disc",
                        m.role === "user" ? "bg-primary text-primary-foreground" : "bg-muted",
                      )}
                    >
                      <ReactMarkdown>{m.content}</ReactMarkdown>
                    </div>
                  )}
                  {(m.cards ?? []).map((c) => (
                    <ResultCard key={`${m.id}-${c.id}`} card={c} portal={portal} onAct={act} />
                  ))}
                </div>
              </div>
            ))}
            {activity && (
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <Loader2Icon className="size-4 animate-spin" /> {activity}…
              </p>
            )}
            <div ref={endRef} />
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void send(input);
            }}
            className="flex gap-2"
          >
            <textarea
              aria-label="Message the assistant"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void send(input);
                }
              }}
              rows={2}
              maxLength={4000}
              placeholder="Message the assistant…"
              className="flex-1 resize-none rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
            />
            <Button type="submit" size="icon-lg" aria-label="Send" disabled={busy || !input.trim()}>
              {busy ? <Loader2Icon className="animate-spin" /> : <SendIcon />}
            </Button>
          </form>
        </CardContent>
      </Card>

      <aside>
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">What I remember</CardTitle>
          </CardHeader>
          <CardContent>
            {memories.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                Nothing yet. Tell me about your goals and I&apos;ll remember them.
              </p>
            ) : (
              <ul className="grid gap-2 text-xs">
                {memories.map((m) => (
                  <li key={m.id} className="flex items-start gap-2">
                    <span className="flex-1">{m.content}</span>
                    <button
                      type="button"
                      aria-label="Forget this"
                      onClick={async () => {
                        await api.DELETE("/api/v1/assistant/memories/{memory_id}", {
                          params: { path: { memory_id: m.id } },
                        });
                        void loadMemories();
                      }}
                      className="text-muted-foreground hover:text-foreground"
                    >
                      <Trash2Icon className="size-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </aside>
    </div>
  );
}

function ResultCard({
  card,
  portal,
  onAct,
}: {
  card: ChatCard;
  portal: "candidate" | "company";
  onAct: (c: ChatCard, d: "confirm" | "cancel") => void;
}) {
  if (card.type === "action") {
    const pending = card.status === "pending";
    return (
      <div className="grid gap-2 rounded-xl border-2 border-dashed border-primary/40 p-3 text-sm">
        <p className="font-medium">{card.title}</p>
        {card.details && card.details.length > 0 && (
          <ul className="grid gap-0.5 text-xs text-muted-foreground">
            {card.details.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
        )}
        {pending ? (
          <div className="flex gap-2">
            <Button size="sm" onClick={() => onAct(card, "confirm")}>
              <CheckIcon /> Confirm
            </Button>
            <Button size="sm" variant="ghost" onClick={() => onAct(card, "cancel")}>
              <XIcon /> Cancel
            </Button>
          </div>
        ) : (
          <p className="text-xs font-medium capitalize text-muted-foreground">{card.status}</p>
        )}
      </div>
    );
  }
  const href =
    card.type === "job"
      ? portal === "candidate"
        ? `/candidate/jobs/${card.id}`
        : `/company/jobs/${card.id}`
      : `/company/candidates/${card.id}`;
  return (
    <Link href={href} className="grid gap-1 rounded-xl border p-3 text-sm hover:bg-muted/50">
      <span className="flex items-center justify-between gap-2">
        <span className="font-medium">
          {card.title ?? "Candidate"}
          {card.company ? ` · ${card.company}` : ""}
          {card.years != null ? ` · ${card.years} yrs` : ""}
        </span>
        {card.score != null && card.band && <MatchBadge score={card.score} band={card.band} />}
      </span>
      {card.highlights && card.highlights.length > 0 && (
        <span className="text-xs text-muted-foreground">{card.highlights.slice(0, 2).join(" · ")}</span>
      )}
      {card.skills && card.skills.length > 0 && (
        <span className="text-xs text-muted-foreground">{card.skills.join(", ")}</span>
      )}
    </Link>
  );
}
