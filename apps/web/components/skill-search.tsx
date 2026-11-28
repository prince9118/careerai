"use client";

import { useEffect, useId, useRef, useState } from "react";

import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import { cn } from "@/lib/utils";

/** Accessible combobox over the skills taxonomy. Enter on free text adds it as typed. */
export function SkillSearch({ onPick }: { onPick: (name: string) => void }) {
  const [q, setQ] = useState("");
  const [options, setOptions] = useState<{ id: number; name: string; category: string }[]>([]);
  const [active, setActive] = useState(-1);
  const listId = useId();
  const seq = useRef(0);

  useEffect(() => {
    const term = q.trim();
    if (!term) return;
    const mine = ++seq.current;
    const t = setTimeout(async () => {
      const { data } = await api.GET("/api/v1/skills", { params: { query: { q: term, limit: 8 } } });
      if (mine === seq.current) {
        setOptions(data ?? []);
        setActive(-1);
      }
    }, 150);
    return () => clearTimeout(t);
  }, [q]);

  function pick(name: string) {
    onPick(name);
    setQ("");
    setOptions([]);
  }

  return (
    <div className="relative max-w-md">
      <Input
        role="combobox"
        aria-label="Add a skill"
        aria-expanded={options.length > 0}
        aria-controls={listId}
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        placeholder="Add a skill, e.g. Python"
        value={q}
        onChange={(e) => {
          setQ(e.target.value);
          if (!e.target.value.trim()) setOptions([]);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((a) => Math.min(a + 1, options.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, -1));
          } else if (e.key === "Enter") {
            e.preventDefault();
            pick(active >= 0 ? options[active]!.name : q);
          } else if (e.key === "Escape") {
            setOptions([]);
          }
        }}
      />
      {options.length > 0 && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 w-full overflow-hidden rounded-lg border bg-popover shadow-md"
        >
          {options.map((o, i) => (
            <li
              key={o.id}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(o.name);
              }}
              className={cn(
                "flex cursor-pointer justify-between px-3 py-1.5 text-sm",
                i === active ? "bg-muted" : "hover:bg-muted",
              )}
            >
              <span>{o.name}</span>
              <span className="text-xs text-muted-foreground capitalize">{o.category}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
