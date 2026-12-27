"use client";
import Chart, { COLORS } from "@/components/chart";
import { Badge, Card, Page, Table } from "@/components/ui";
import { useApi } from "@/lib/api";

const num = (v: number | null) => (v === null ? "—" : v.toLocaleString("en-US"));

export default function Sentiment() {
  const { data, error } = useApi("/sentiment");
  return (
    <Page title="Market Sentiment" subtitle="Global risk environment and speculative positioning." data={data} error={error}>
      {data && (
        <>
          <Card title="Current regime">
            <p><Badge value={data.regime} /></p>
            <ul>{data.factors.map((f: string) => <li key={f}>{f}</li>)}</ul>
          </Card>
          <div className="grid">
            {[["equity", "Equity index"], ["vix", "Volatility index"], ["gold", "Gold"]].map(([k, label], i) => (
              <Card key={k} title={label}><Chart height={180} lines={[{ name: label, color: COLORS[i], points: data.series[k] }]} /></Card>
            ))}
          </div>
          <Card title="Speculative positioning · CFTC (automatic collection)">
            {data.cot.length === 0 ? <p className="muted">No CFTC report collected yet.</p> : (
              <Table rows={data.cot} columns={[
                { key: "currency", label: "Contract" , render: (r: any) => r.is_proxy ? "USD · DXY proxy" : r.currency },
                { key: "long", label: "Long", render: (r: any) => num(r.long) },
                { key: "short", label: "Short", render: (r: any) => num(r.short) },
                { key: "net", label: "Net", render: (r: any) => num(r.net) },
                { key: "weekly_change", label: "Weekly change", render: (r: any) => num(r.weekly_change) },
                { key: "open_interest", label: "Open interest", render: (r: any) => num(r.open_interest) },
                { key: "net_pct_oi", label: "Net % of OI", render: (r: any) => `${r.net_pct_oi}%` },
                { key: "percentile", label: "Percentile", render: (r: any) => (r.percentile === null ? "—" : `${r.percentile} (${r.weeks} wks)`) },
                { key: "report_date", label: "Positions as of", render: (r: any) => `${r.report_date}${r.stale ? " · OUT OF DATE" : ""}` },
                { key: "available_date", label: "Available since", render: (r: any) => `${r.available_date}${r.date_estimated ? " (estimated)" : ""}` },
              ]} />
            )}
            <p className="muted">Weekly, delayed data on futures and options (non-commercial traders). It is not the whole spot FX market. USD is represented by the ICE Dollar Index contract (proxy), not a direct USD currency future, and is excluded from the USD COT scoring input.</p>
          </Card>
          {data.positioning.length > 0 && (
            <Card title="Other positioning figures">
              <Table rows={data.positioning} columns={[
                { key: "currency", label: "Currency" },
                { key: "net", label: "Net contracts", render: (r: any) => num(r.net) },
                { key: "day", label: "Date" },
                { key: "method", label: "Origin" },
              ]} />
            </Card>
          )}
        </>
      )}
    </Page>
  );
}
