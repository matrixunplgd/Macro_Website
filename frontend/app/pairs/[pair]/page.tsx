"use client";
import { use, useState } from "react";
import { Badge, Card, Notice, Page, SignInPrompt, Table } from "@/components/ui";
import { api, fmt, pairName, signed, stamp, useApi } from "@/lib/api";

const List = ({ items, empty }: { items?: string[]; empty: string }) =>
  items?.length ? <ul>{items.map((i) => <li key={i}>{i}</li>)}</ul> : <p className="muted">{empty}</p>;

export default function PairPage({ params }: { params: Promise<{ pair: string }> }) {
  const { pair } = use(params);
  const { data, error } = useApi(`/pairs/${pair}`);
  const [message, setMessage] = useState("");
  const [summary, setSummary] = useState<{ text: string; generated_by: string } | null>(null);
  const act = (p: Promise<unknown>, ok: string) => p.then(() => setMessage(ok)).catch((e) => setMessage(e.message));

  return (
    <Page title={pairName(pair)} subtitle="Fundamental comparison. Horizon 2–5 days." data={data} error={error}>
      {data && (
        <>
          <div className="stats">
            <Card><span className="muted">Outlook</span><div className="stat"><b><Badge value={data.direction} /></b></div></Card>
            <Card><span className="muted">Score gap</span><div className="stat"><b>{signed(data.differential)}</b></div></Card>
            {!data.limited && (
              <>
                <Card><span className="muted">Strength of conviction (adjusted)</span><div className="stat"><b>{data.adjusted?.toFixed(0) ?? "No data"}</b></div></Card>
                <Card><span className="muted">Event risk</span><div className="stat"><b><Badge value={data.event_risk} /></b></div></Card>
              </>
            )}
          </div>
          {data.limited ? <SignInPrompt what="factors, scenarios and invalidation conditions" /> : (
            <>
              <div className="filters">
                <button onClick={() => act(api(`/me/watchlist/${pair}`, "PUT"), "Added to your watchlist")}>Add to watchlist</button>
                <button onClick={() => act(api(`/me/saved/${pair}`, "POST"), "Analysis saved")}>Save analysis</button>
                <button onClick={() => api(`/pairs/${pair}/summary`).then(setSummary).catch((e) => setMessage(e.message))}>Explain in plain words</button>
              </div>
              {message && <Notice tone="good">{message}</Notice>}
              {summary && <Card title={summary.generated_by === "rules" ? "Summary" : `AI summary (${summary.generated_by})`}><p>{summary.text}</p></Card>}
              {data.setup && <Notice tone="good">Active setup: {data.setup.direction}, expires {stamp(data.setup.expires_at)}.</Notice>}
              <div className="grid">
                <Card title="Currency comparison">
                  <Table rows={data.comparison} columns={[
                    { key: "label", label: "Measure" },
                    { key: "base", label: pair.slice(0, 3), render: (r: any) => fmt(r.base, 2) },
                    { key: "quote", label: pair.slice(3), render: (r: any) => fmt(r.quote, 2) },
                    { key: "gap", label: "Gap", render: (r: any) => (r.base === null || r.quote === null ? "No data" : signed(r.base - r.quote, 2)) },
                  ]} />
                </Card>
                <Card title="Fundamental outlook">
                  <h3 className="good-text">Factors supporting the outlook</h3><List items={data.positive} empty="None" />
                  <h3 className="bad-text">Factors against it</h3><List items={data.negative} empty="None" />
                  <h3>Main risks</h3><List items={data.risks} empty="No major release before expiry" />
                  <h3>Changes since previous analysis</h3><List items={data.changes} empty="No change" />
                </Card>
                <Card title="Operational outlook">
                  <p>Primary horizon: 2–5 days · maximum setup duration: 5 days</p>
                  <p>Expected direction: <Badge value={data.direction} /></p>
                  <p>Fundamental score {data.fundamental?.toFixed(0) ?? "No data"}, event penalty −{data.event_penalty ?? 0}, policy conflict −{data.coherence_penalty ?? 0}</p>
                  <h3>Invalidation conditions</h3><List items={data.invalidation} empty="Not available" />
                </Card>
                <Card title="Upcoming events">
                  <Table rows={data.events} empty="No event recorded." columns={[
                    { key: "at", label: "Time", render: (r: any) => stamp(r.at) },
                    { key: "currency", label: "Ccy" }, { key: "title", label: "Event" },
                  ]} />
                </Card>
              </div>
              <div className="grid">
                {(data.scenarios || []).map((s: any) => (
                  <Card key={s.name} title={`${s.name} scenario · ${s.horizon}`}>
                    <p><b>Trigger:</b> {s.trigger}</p>
                    <p><b>Invalidated if:</b> {s.invalidation}</p>
                  </Card>
                ))}
              </div>
            </>
          )}
        </>
      )}
    </Page>
  );
}
