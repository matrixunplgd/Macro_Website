"use client";
import { useState } from "react";
import Chart, { COLORS } from "@/components/chart";
import { Card, Page, Table } from "@/components/ui";
import { day, fmt, useApi } from "@/lib/api";
import { teUrl } from "@/lib/te";

const CCY = ["USD", "EUR", "JPY", "GBP", "CHF", "CAD", "AUD", "NZD"];

export default function Indicators() {
  const [currency, setCurrency] = useState("USD");
  const [indicator, setIndicator] = useState("cpi_yoy");
  const [compare, setCompare] = useState("");
  const [years, setYears] = useState(5);
  const { data, error } = useApi(`/indicators?currency=${currency}&indicator=${indicator}`);
  const other = useApi(`/indicators?currency=${compare || currency}&indicator=${indicator}`);
  const since = new Date(Date.now() - years * 365.25 * 864e5).toISOString().slice(0, 10);
  const points = (d: any) => d.rows.filter((r: any) => r.period >= since).map((r: any) => ({ day: r.period, value: r.actual }));
  const num = (key: string, label: string) => ({ key, label, render: (r: any) => fmt(r[key], 2) });

  return (
    <Page title="Economic Indicators" subtitle="Reference period and availability date are shown separately; private pasted snapshots use their capture date when the exact release date is unavailable." data={data} error={error}>
      {data && (
        <>
          <div className="filters">
            <select value={currency} onChange={(e) => setCurrency(e.target.value)} aria-label="Currency">{CCY.map((c) => <option key={c}>{c}</option>)}</select>
            <select value={indicator} onChange={(e) => setIndicator(e.target.value)} aria-label="Indicator">
              {data.options.map((o: any) => <option key={o.code} value={o.code}>{o.label}</option>)}
            </select>
            <select value={compare} onChange={(e) => setCompare(e.target.value)} aria-label="Compare with">
              <option value="">Compare with…</option>{CCY.filter((c) => c !== currency).map((c) => <option key={c}>{c}</option>)}
            </select>
            <select value={years} onChange={(e) => setYears(+e.target.value)} aria-label="Period">
              {[1, 2, 5, 10].map((y) => <option key={y} value={y}>Last {y} year{y > 1 ? "s" : ""}</option>)}
            </select>
          </div>
          <Card title={`${data.currency} · ${data.label} (${data.unit}, ${data.frequency})`}>
            <p className="muted">Trend: {data.trend ?? "No data"} · last publication {data.age_days ?? "?"} days ago</p>
            {teUrl(data.currency, indicator) && (
              <p><a href={teUrl(data.currency, indicator)!} target="_blank" rel="noreferrer">See the full chart on Trading Economics ↗</a></p>
            )}
            <Chart lines={[
              { name: currency, color: COLORS[0], points: points(data) },
              ...(compare && other.data?.currency === compare ? [{ name: compare, color: COLORS[1], points: points(other.data) }] : []),
            ]} />
          </Card>
          <Card title="Publications and revisions">
            <Table rows={[...data.rows].reverse()} columns={[
              { key: "period", label: "Reference period", render: (r: any) => day(r.period) },
              { key: "published", label: "Published / captured", render: (r: any) => day(r.published) },
              num("actual", "Actual"), num("previous", "Previous"), num("revised_previous", "Revised previous"),
              num("consensus", "Consensus"), num("surprise", "Surprise"), num("first_release", "First release"),
              { key: "source", label: "Source" },
              { key: "updated", label: "Last updated", render: (r: any) => day(r.updated) },
            ]} />
          </Card>
        </>
      )}
    </Page>
  );
}
