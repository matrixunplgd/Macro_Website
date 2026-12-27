"use client";
import Link from "next/link";
import { ReactNode, useState } from "react";
import { pairName } from "@/lib/api";

export function Page({ title, subtitle, children, data, error }: {
  title: string; subtitle?: string; children: ReactNode; data?: unknown; error?: string;
}) {
  return (
    <>
      <header className="page-head">
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </header>
      {error ? <Notice tone="bad">{error}</Notice> : data === null ? <p className="muted">Loading…</p> : children}
    </>
  );
}

export const Card = ({ title, children, wide }: { title?: string; children: ReactNode; wide?: boolean }) => (
  <section className={`card ${wide ? "wide" : ""}`}>
    {title && <h2>{title}</h2>}
    {children}
  </section>
);

export const Notice = ({ children, tone = "warn" }: { children: ReactNode; tone?: "warn" | "bad" | "good" }) => (
  <div className={`notice ${tone}`}>{children}</div>
);

const TONES: Record<string, string> = {
  Bullish: "good", "Very Strong": "good", Strong: "good", Improving: "good", "Risk-On": "good", Successful: "good", Hawkish: "good", Active: "good", Tightening: "good", Positive: "good",
  Bearish: "bad", "Very Weak": "bad", Weak: "bad", Deteriorating: "bad", "Risk-Off": "bad", Failed: "bad", Dovish: "bad", Invalidated: "bad", Easing: "bad", High: "bad", high: "bad",
  Medium: "warn", medium: "warn", Mixed: "warn", "Pending review": "warn", "Insufficient data": "warn",
};

export const Badge = ({ value }: { value?: string | null }) =>
  value ? <span className={`badge ${TONES[value] || ""}`}>{value}</span> : <span className="muted">No data</span>;

export const PairLink = ({ pair }: { pair: string }) => <Link href={`/pairs/${pair}`}>{pairName(pair)}</Link>;

export const Ccy = ({ code }: { code: string }) => <span className={`ccy ${code}`}>{code}</span>;

export function Ring({ value, tone }: { value: number; tone?: string }) {
  return (
    <span className={`ring ${tone === "Bearish" ? "bad" : "good"}`} style={{ "--v": value } as React.CSSProperties}>
      <b>{value.toFixed(0)}</b>
    </span>
  );
}

export function ScoreBar({ value }: { value: number | null }) {
  if (value === null || value === undefined) return <span className="muted">No data</span>;
  return (
    <span className="score">
      <span className="track">
        <span style={{ width: `${value}%`, background: value >= 60 ? "var(--good)" : value < 40 ? "var(--bad)" : "var(--mid)" }} />
      </span>
      <b>{value.toFixed(0)}</b>
    </span>
  );
}

export type Column<T> = { key: string; label: string; render?: (row: T) => ReactNode; sort?: (row: T) => number | string | null };

/** Sortable table. Missing values always sort last. */
export function Table<T>({ rows, columns, empty = "No data" }: { rows: T[]; columns: Column<T>[]; empty?: string }) {
  const [order, setOrder] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const value = (row: T, c: Column<T>) => (c.sort ? c.sort(row) : ((row as any)[c.key] ?? null));
  const sorted = [...rows];
  if (order) {
    const column = columns.find((c) => c.key === order.key)!;
    sorted.sort((a, b) => {
      const x = value(a, column), y = value(b, column);
      if (x === y) return 0;
      if (x === null) return 1;
      if (y === null) return -1;
      return (x < y ? -1 : 1) * order.dir;
    });
  }
  if (!rows.length) return <p className="muted">{empty}</p>;
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key}>
                <button onClick={() => setOrder({ key: c.key, dir: order?.key === c.key && order.dir === 1 ? -1 : 1 })}>
                  {c.label} {order?.key === c.key ? (order.dir === 1 ? "▲" : "▼") : ""}
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row, i) => (
            <tr key={i}>
              {columns.map((c) => (
                <td key={c.key}>{c.render ? c.render(row) : ((row as any)[c.key] ?? <span className="muted">No data</span>)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const SignInPrompt = ({ what }: { what: string }) => (
  <Notice>
    <Link href="/signup">Create a free account</Link> or <Link href="/login">sign in</Link> to see {what}.
  </Notice>
);
