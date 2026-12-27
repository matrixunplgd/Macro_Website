"use client";
import { useState } from "react";
import { COLORS } from "@/components/chart";
import { Card } from "@/components/ui";
import { useApi } from "@/lib/api";

type Point = { day: string; ratio: number; momentum: number };
type Series = { currency: string; points: Point[] };

const W = 900;
const H = 560;
const M = 36;

export default function Rrg() {
  const { data, error } = useApi<{ series: Series[]; reason: string | null }>("/rotation");
  const [hidden, setHidden] = useState<string[]>([]);
  const all = data?.series || [];
  const shown = all.filter((s) => !hidden.includes(s.currency));
  const points = shown.flatMap((s) => s.points);

  // 100 stays in the middle, so the four quadrants keep the same size.
  const span = (key: "ratio" | "momentum") => Math.max(0.2, ...points.map((p) => Math.abs(p[key] - 100))) * 1.15;
  const sx = span("ratio");
  const sy = span("momentum");
  const x = (v: number) => M + ((v - 100 + sx) / (2 * sx)) * (W - 2 * M);
  const y = (v: number) => H - M - ((v - 100 + sy) / (2 * sy)) * (H - 2 * M);

  const quadrants = [
    { name: "IMPROVING", left: M, top: M, color: "#6f9fd8", at: "start" as const },
    { name: "LEADING", left: W / 2, top: M, color: "#6cc07a", at: "end" as const },
    { name: "LAGGING", left: M, top: H / 2, color: "#d0706a", at: "start" as const },
    { name: "WEAKENING", left: W / 2, top: H / 2, color: "#d9b45a", at: "end" as const },
  ];

  return (
    <Card title="Currency rotation">
      <p className="muted">
        Each currency against an average of all eight, from daily exchange rates. The large dot is the latest day; points are 4 trading days apart. Price-based: it does not change any score.
      </p>
      {error && <p>{error}</p>}
      {data?.reason && <p className="muted">No data: {data.reason}</p>}
      {all.length > 0 && (
        <>
          <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} role="img" aria-label="Relative rotation of the eight currencies">
            {quadrants.map((q) => (
              <g key={q.name}>
                <rect x={q.left} y={q.top} width={W / 2 - M} height={H / 2 - M} fill={q.color} opacity={0.09} />
                <text x={q.at === "start" ? q.left + 12 : q.left + W / 2 - M - 12} y={q.top === M ? M + 22 : H - M - 12}
                  textAnchor={q.at} fill={q.color} fontSize={13} fontWeight={700}>{q.name}</text>
              </g>
            ))}
            <line x1={W / 2} x2={W / 2} y1={M} y2={H - M} stroke="#8b96ab" strokeDasharray="5 5" opacity={0.5} />
            <line x1={M} x2={W - M} y1={H / 2} y2={H / 2} stroke="#8b96ab" strokeDasharray="5 5" opacity={0.5} />
            {shown.map((s) => {
              const color = COLORS[all.indexOf(s)];
              const last = s.points[s.points.length - 1];
              return (
                <g key={s.currency}>
                  <polyline points={s.points.map((p) => `${x(p.ratio)},${y(p.momentum)}`).join(" ")} fill="none" stroke={color} strokeWidth={2} />
                  {s.points.map((p) => (
                    <circle key={p.day} cx={x(p.ratio)} cy={y(p.momentum)} r={3} fill={color}>
                      <title>{`${s.currency} ${p.day}: ratio ${p.ratio.toFixed(2)}, momentum ${p.momentum.toFixed(2)}`}</title>
                    </circle>
                  ))}
                  <circle cx={x(last.ratio)} cy={y(last.momentum)} r={8} fill={color} stroke="#0c111c" strokeWidth={2} />
                  <text x={x(last.ratio) + 12} y={y(last.momentum) + 4} fill="currentColor" fontSize={13} fontWeight={700}>{s.currency}</text>
                </g>
              );
            })}
            <text x={W / 2} y={H - 10} textAnchor="middle" fill="#8b96ab" fontSize={12}>Relative strength ratio (100 = its 20-day average) →</text>
            <text transform={`translate(16 ${H / 2}) rotate(-90)`} textAnchor="middle" fill="#8b96ab" fontSize={12}>Relative strength momentum →</text>
          </svg>
          <div className="legend">
            {all.map((s, i) => (
              <button key={s.currency} type="button" aria-pressed={!hidden.includes(s.currency)}
                style={{ opacity: hidden.includes(s.currency) ? 0.4 : 1 }}
                onClick={() => setHidden((h) => (h.includes(s.currency) ? h.filter((c) => c !== s.currency) : [...h, s.currency]))}>
                <span style={{ color: COLORS[i] }}>●</span> {s.currency}
              </button>
            ))}
          </div>
        </>
      )}
    </Card>
  );
}
