"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, day, stamp, useApi } from "@/lib/api";
import { useAuth } from "@/components/shell";
import { Badge, Card, Ccy, Page, PairLink, Ring, SignInPrompt, Table } from "@/components/ui";

export default function Dashboard() {
  const { data, error } = useApi("/dashboard");
  const { user } = useAuth();
  const [hidden, setHidden] = useState<string[]>([]);
  useEffect(() => {
    if (user) api("/me/settings").then((s) => setHidden(s.preferences.dashboard.hidden)).catch(() => {});
  }, [user]);
  const show = (key: string) => !hidden.includes(key);
  const scoredCount = data?.ranking?.filter((r: any) => r.total !== null).length ?? 0;

  return (
    <Page title="Macro Intelligence Dashboard" subtitle="Fundamental insights. Currency strength. Trading opportunities." data={data} error={error}>
      {data && (
        <>
          {scoredCount === 0 && !data.limited && (
            <div className="notice warn">
              <strong>Scores not published: macro data are missing.</strong>
              <p>The collection service is running, but the four required macro series (inflation, unemployment, employment and GDP) do not yet have enough verified observations with their actual release dates. Monetary and sentiment inputs are kept separate; no neutral values or estimates are substituted.</p>
              <p><Link href="/data-health">Open data health to see exactly what is missing →</Link></p>
            </div>
          )}
          <div className="hero">
            <Leader label="Strongest currency" item={data.strongest} tone="good" />
            <Leader label="Weakest currency" item={data.weakest} tone="bad" />
            <Card>
              <span className="label">Market conditions</span>
              <dl>
                <dt>Risk sentiment</dt><dd><Badge value={data.sentiment} /></dd>
                <dt>Macro outlook</dt><dd><Badge value={data.outlook} /></dd>
                <dt>Active setups</dt><dd><b>{data.active_setups}</b></dd>
                <dt>High-impact events (7d)</dt><dd><b>{data.high_impact_events}</b></dd>
              </dl>
            </Card>
          </div>
          {data.limited && <SignInPrompt what="the full dashboard" />}
          <div className="grid">
            <Card title="Currency strength">
              <ol className="ranking">
                {data.ranking.map((r: any) => (
                  <li key={r.currency}>
                    <Ccy code={r.currency} />
                    <span className="bar">
                      {r.total !== null && <i className={r.total >= 60 ? "good" : r.total < 40 ? "bad" : ""} style={{ width: `${r.total}%` }} />}
                    </span>
                    <b>{r.total?.toFixed(0) ?? "—"}</b>
                    <Badge value={r.classification} />
                    {!data.limited && r.total === null && (
                      <small className="muted">Macro {r.macro == null ? "—" : r.macro.toFixed(0)} · Monetary {r.monetary == null ? "—" : r.monetary.toFixed(0)} · Sentiment {r.sentiment == null ? "—" : r.sentiment.toFixed(0)}</small>
                    )}
                  </li>
                ))}
              </ol>
            </Card>
            {show("setups") && (
              <Card title="Best opportunities">
                {data.setups.length ? (
                  <ul className="opps">
                    {data.setups.map((s: any) => (
                      <li key={s.id}>
                        <Ring value={s.adjusted} tone={s.direction} />
                        <span><PairLink pair={s.pair} /><small>Adjusted score</small></span>
                        <Badge value={s.direction} />
                      </li>
                    ))}
                  </ul>
                ) : <p className="muted">No setup meets the criteria right now.</p>}
              </Card>
            )}
            {show("events") && (
              <Card title="Next major releases">
                <Table rows={data.events} empty="No high-impact event recorded." columns={[
                  { key: "at", label: "Time", render: (r: any) => stamp(r.at) },
                  { key: "currency", label: "Ccy" },
                  { key: "title", label: "Event" },
                ]} />
              </Card>
            )}
            {!data.limited && show("policy") && (
              <Card title="Latest policy rate changes">
                <Table rows={data.rate_changes} empty="No recent change." columns={[
                  { key: "day", label: "Date", render: (r: any) => day(r.day) },
                  { key: "currency", label: "Ccy" },
                  { key: "to", label: "Rate", render: (r: any) => `${r.from.toFixed(2)}% → ${r.to.toFixed(2)}%` },
                ]} />
              </Card>
            )}
            {!data.limited && show("bias") && (
              <Card title="Fundamental bias changes">
                {data.bias_changes.length ? (
                  <ul>{data.bias_changes.map((b: any) => <li key={b.pair}><PairLink pair={b.pair} />: {b.from} → {b.to}</li>)}</ul>
                ) : <p className="muted">No change since the previous analysis.</p>}
              </Card>
            )}
          </div>
        </>
      )}
    </Page>
  );
}

const Leader = ({ label, item, tone }: { label: string; item: any; tone: "good" | "bad" }) => (
  <section className={`card leader ${tone}`}>
    <span className="label">{label}</span>
    {item ? (
      <>
        <strong>{item.currency}</strong>
        <span className="muted">{item.name}</span>
        <em>{item.total.toFixed(0)}<small>/100</small></em>
      </>
    ) : <strong>No data</strong>}
  </section>
);
