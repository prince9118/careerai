"use client";

import { useState } from "react";

/**
 * Single-series bar charts (one validated hue: blue #257de0 light / #338ced dark).
 * Thin bars (<=24px), 4px rounded data-end, value at the tip, hover tooltip, and a
 * visually-hidden table so the data is never chart-only.
 */

export type Datum = { label: string; value: number; detail?: string };

function SrTable({ caption, data, valueLabel }: { caption: string; data: Datum[]; valueLabel: string }) {
  return (
    <table className="sr-only">
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">Item</th>
          <th scope="col">{valueLabel}</th>
        </tr>
      </thead>
      <tbody>
        {data.map((d) => (
          <tr key={d.label}>
            <th scope="row">{d.label}</th>
            <td>
              {d.value}
              {d.detail ? ` (${d.detail})` : ""}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Horizontal bars: ranked or ordered categories such as funnel stages. */
export function BarList({
  data,
  caption,
  valueLabel = "Count",
}: {
  data: Datum[];
  caption: string;
  valueLabel?: string;
}) {
  const max = Math.max(1, ...data.map((d) => d.value));
  const [hover, setHover] = useState<number | null>(null);
  return (
    <figure className="grid gap-2">
      <SrTable caption={caption} data={data} valueLabel={valueLabel} />
      <div aria-hidden className="grid gap-2.5">
        {data.map((d, i) => (
          <div
            key={d.label}
            className="relative grid grid-cols-[7rem_1fr] items-center gap-3"
            onMouseEnter={() => setHover(i)}
            onMouseLeave={() => setHover(null)}
          >
            <span className="truncate text-sm text-muted-foreground">{d.label}</span>
            <div className="flex items-center gap-2">
              <div
                className="h-5 max-h-6 rounded-r-[4px] bg-[#257de0] transition-opacity dark:bg-[#338ced]"
                style={{
                  width: `${Math.max(d.value ? 1.5 : 0, (d.value / max) * 85)}%`,
                  opacity: hover === null || hover === i ? 1 : 0.55,
                }}
              />
              <span className="text-sm tabular-nums">{d.value}</span>
            </div>
            {hover === i && d.detail && (
              <div className="pointer-events-none absolute top-full left-28 z-10 mt-1 rounded-md border bg-popover px-2 py-1 text-xs shadow-sm">
                <span className="font-medium">{d.label}</span>: {d.value} · {d.detail}
              </div>
            )}
          </div>
        ))}
      </div>
    </figure>
  );
}

/** Vertical columns over time (e.g. applications per week). */
export function ColumnChart({
  data,
  caption,
  valueLabel = "Count",
}: {
  data: Datum[];
  caption: string;
  valueLabel?: string;
}) {
  const max = Math.max(1, ...data.map((d) => d.value));
  const [hover, setHover] = useState<number | null>(null);
  const H = 120;
  return (
    <figure className="grid gap-2">
      <SrTable caption={caption} data={data} valueLabel={valueLabel} />
      <div aria-hidden className="relative">
        <div className="flex h-[140px] items-end gap-[2px] border-b border-border/60">
          {data.map((d, i) => (
            <div
              key={d.label}
              className="relative flex flex-1 flex-col items-center justify-end"
              style={{ height: H + 20 }}
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
            >
              {(hover === i || i === data.length - 1) && d.value > 0 && (
                <span className="mb-1 text-xs tabular-nums">{d.value}</span>
              )}
              <div
                className="w-full max-w-6 rounded-t-[4px] bg-[#257de0] dark:bg-[#338ced]"
                style={{
                  height: `${(d.value / max) * H}px`,
                  minHeight: d.value ? 2 : 0,
                  opacity: hover === null || hover === i ? 1 : 0.55,
                }}
              />
              {hover === i && (
                <div className="pointer-events-none absolute -top-2 z-10 -translate-y-full rounded-md border bg-popover px-2 py-1 text-xs whitespace-nowrap shadow-sm">
                  {d.label}: <span className="font-medium tabular-nums">{d.value}</span>
                </div>
              )}
            </div>
          ))}
        </div>
        <div className="mt-1 flex gap-[2px] text-[10px] text-muted-foreground">
          {data.map((d, i) => (
            <span key={d.label} className="flex-1 text-center">
              {i % 2 === 0 ? d.label : ""}
            </span>
          ))}
        </div>
      </div>
    </figure>
  );
}
