"use client";
import { createChart, LineSeries } from "lightweight-charts";
import { useEffect, useRef } from "react";

export type Line = { name: string; color: string; points: { day: string; value: number | null }[] };

export const COLORS = ["#4e9cf5", "#e8b04b", "#45c08a", "#e5646e", "#a98bf0", "#3fc4d4", "#d981b7", "#9aa7bd"];

export default function Chart({ lines, height = 280 }: { lines: Line[]; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const key = JSON.stringify(lines);
  useEffect(() => {
    if (!ref.current) return;
    const chart = createChart(ref.current, {
      height,
      autoSize: true,
      layout: { background: { color: "transparent" }, textColor: "#8a94ad" },
      grid: { vertLines: { color: "#1c2438" }, horzLines: { color: "#1c2438" } },
      rightPriceScale: { borderColor: "#232c44" },
      timeScale: { borderColor: "#232c44" },
    });
    for (const line of lines) {
      const series = chart.addSeries(LineSeries, { color: line.color, lineWidth: 2, title: "", priceLineVisible: false });
      const points = new Map<string, number>();
      for (const p of line.points) if (p.value !== null) points.set(p.day, p.value);
      series.setData([...points].sort(([a], [b]) => a.localeCompare(b)).map(([time, value]) => ({ time, value })));
    }
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [key, height]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!lines.some((l) => l.points.length)) return <p className="muted">No data</p>;
  return (
    <>
      <div className="legend">
        {lines.map((l) => (
          <span key={l.name}><i style={{ background: l.color }} />{l.name}</span>
        ))}
      </div>
      <div ref={ref} style={{ height }} />
    </>
  );
}
