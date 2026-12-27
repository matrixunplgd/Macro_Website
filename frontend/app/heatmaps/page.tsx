"use client";
import Link from "next/link";
import { useState } from "react";
import { Card, Page, SignInPrompt } from "@/components/ui";
import { signed, useApi } from "@/lib/api";

export default function Heatmaps() {
  const [view, setView] = useState<"fundamental" | "performance">("fundamental");
  const [days, setDays] = useState(7);
  const { data, error } = useApi(`/heatmaps?days=${days}`);

  // Row currency against column currency; the sign flips for the mirrored cell.
  function value(row: string, col: string): { v: number | null; pair: string } {
    const direct = row + col, inverse = col + row;
    const gaps = Object.fromEntries(data.fundamental.map((p: any) => [p.pair, p.differential]));
    const source = view === "fundamental" ? gaps : data.performance;
    if (direct in gaps) return { v: source[direct] ?? null, pair: direct };
    const v = source[inverse] ?? null;
    return { v: v === null ? null : -v, pair: inverse };
  }
  const color = (v: number | null) => {
    if (v === null) return "transparent";
    const strength = Math.min(1, Math.abs(v) / (view === "fundamental" ? 40 : days <= 7 ? 1.5 : 5));
    return `rgba(${v >= 0 ? "69,192,138" : "229,100,110"},${0.08 + strength * 0.55})`;
  };

  return (
    <Page title="Market Heatmaps" subtitle="Each cell reads row currency versus column currency." data={data} error={error}>
      {data && (
        <>
          <div className="filters">
            <select value={view} onChange={(e) => setView(e.target.value as any)} aria-label="View">
              <option value="fundamental">Fundamental heatmap</option><option value="performance">Market performance heatmap</option>
            </select>
            {view === "performance" && (
              <select value={days} onChange={(e) => setDays(+e.target.value)} aria-label="Period">
                {[1, 7, 30, 90].map((d) => <option key={d} value={d}>{d} day{d > 1 ? "s" : ""}</option>)}
              </select>
            )}
          </div>
          {data.limited && <SignInPrompt what="clickable pair analyses" />}
          <Card title={view === "fundamental" ? "Score gap (points)" : "Price change (%)"}>
            <div className="scroll">
              <table className="heat">
                <thead><tr><th />{data.currencies.map((c: string) => <th key={c}>{c}</th>)}</tr></thead>
                <tbody>
                  {data.currencies.map((row: string) => (
                    <tr key={row}>
                      <th>{row}</th>
                      {data.currencies.map((col: string) => {
                        if (row === col) return <td key={col} className="muted">—</td>;
                        const { v, pair } = value(row, col);
                        return (
                          <td key={col} style={{ background: color(v) }}>
                            <Link href={`/pairs/${pair}`} title={`${row} vs ${col}`}>{v === null ? "n/a" : signed(v, view === "fundamental" ? 0 : 2)}</Link>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </Page>
  );
}
