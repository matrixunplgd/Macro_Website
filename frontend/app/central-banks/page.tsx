"use client";
import { Badge, Card, Page, Table } from "@/components/ui";
import { day, fmt, useApi } from "@/lib/api";

export default function CentralBanks() {
  const { data, error } = useApi<any[]>("/central-banks");
  const rate = (key: string, label: string) => ({ key, label, render: (r: any) => fmt(r[key], 2) });
  return (
    <Page title="Central Banks" subtitle="Policy rates, stance and market expectations." data={data} error={error}>
      {data && (
        <>
          <Card title="Comparison">
            <Table rows={data} columns={[
              { key: "bank", label: "Central bank", render: (r) => `${r.bank} (${r.currency})` },
              rate("rate", "Rate %"), rate("previous_rate", "Previous %"),
              { key: "cycle", label: "Last 6 months", render: (r) => <Badge value={r.cycle} /> },
              { key: "stance", label: "Stance", render: (r) => <Badge value={r.stance} /> },
              { key: "last_decision", label: "Last decision", render: (r) => day(r.last_decision) },
              { key: "next_meeting", label: "Next meeting", render: (r) => day(r.next_meeting) },
              rate("expected_3m", "Expected 3M % *"),
            ]} />
            <p className="muted">* Market expectation, not a decision. Source date is shown on each card below.</p>
          </Card>
          <div className="grid">
            {data.map((b) => (
              <Card key={b.currency} title={`${b.bank} · ${b.currency}`}>
                <p>{b.statement || "No official statement recorded."}</p>
                {b.statement_url && <p><a href={b.statement_url} target="_blank" rel="noreferrer">Official statement</a></p>}
                {b.outlook && <p><b>Outlook:</b> {b.outlook}</p>}
                <p className="muted">Source: {b.source ?? "No data"} · rate observed {day(b.rate_day)} · expectation dated {day(b.expected_day)}</p>
                {b.changes.length > 0 && <ul>{b.changes.map((c: any) => <li key={c.day}>{day(c.day)}: {c.from.toFixed(2)}% → {c.to.toFixed(2)}%</li>)}</ul>}
              </Card>
            ))}
          </div>
        </>
      )}
    </Page>
  );
}
