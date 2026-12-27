"use client";
import { useState } from "react";
import { Badge, Card, Page, PairLink, Table } from "@/components/ui";
import { fmt, stamp, useApi } from "@/lib/api";

export default function Calendar() {
  const [filters, setFilters] = useState({ currency: "", importance: "", start: "", end: "" });
  const query = new URLSearchParams(Object.entries(filters).filter(([, v]) => v)).toString();
  const { data, error } = useApi<any[]>(`/events?${query}`);
  const set = (k: string) => (e: any) => setFilters({ ...filters, [k]: e.target.value });
  const num = (key: string, label: string) => ({ key, label, render: (r: any) => fmt(r[key], 2) });
  return (
    <Page title="Economic Calendar" subtitle="Times are in UTC." data={data} error={error}>
      <div className="filters">
        <select value={filters.currency} onChange={set("currency")} aria-label="Currency">
          <option value="">All currencies</option>{["USD", "EUR", "JPY", "GBP", "CHF", "CAD", "AUD", "NZD"].map((c) => <option key={c}>{c}</option>)}
        </select>
        <select value={filters.importance} onChange={set("importance")} aria-label="Importance">
          <option value="">All importance</option><option>high</option><option>medium</option><option>low</option>
        </select>
        <input type="date" value={filters.start} onChange={set("start")} aria-label="From" />
        <input type="date" value={filters.end} onChange={set("end")} aria-label="To" />
      </div>
      <Card>
        <Table rows={data || []} empty="No event for these filters." columns={[
          { key: "at", label: "Date and time", render: (r) => stamp(r.at) },
          { key: "currency", label: "Ccy" },
          { key: "title", label: "Event" },
          { key: "importance", label: "Importance", render: (r) => <Badge value={r.importance} /> },
          num("actual", "Actual"), num("forecast", "Forecast"), num("previous", "Previous"),
          { key: "source", label: "Source" },
          { key: "pairs", label: "Related pairs", render: (r) => <details><summary>{r.pairs.length} pairs</summary>{r.pairs.map((p: string) => <div key={p}><PairLink pair={p} /></div>)}</details> },
        ]} />
      </Card>
    </Page>
  );
}
