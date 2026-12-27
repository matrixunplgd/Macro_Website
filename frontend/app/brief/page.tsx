"use client";
import { useAuth } from "@/components/shell";
import { Badge, Card, Notice, Page, PairLink } from "@/components/ui";
import { day, useApi } from "@/lib/api";

type Event = { name: string; date: string };
type Bank = {
  currency: string; bank: string; rate: string; score: number; guidance: string; quote: string; trend_reason: string;
  pricing_bps_2027: number; pricing_next: string; inflation_state: string; labour_state: string;
  parts: { guidance: number; pricing: number; data: number }; sources: string[];
  inflation: { period: string; headline: number; headline_previous: number | null; core: number | null; core_previous: number | null; core_label: string; monthly: number | null; monthly_label: string };
  labour: { period: string; jobs_added: number | null; unemployment: number; unemployment_previous: number | null; note: string | null };
};
type Brief = {
  as_of: string; stale: boolean; age_days: number; pricing_source: string; banks: Bank[];
  mood: { regime: string; message: string; evidence: string[]; sources: string[] };
  top_pairs: { pair: string; gap: number; bias: string; gap_trend: string; reason: string; event: Event | null }[];
};

const num = (v: number | null, unit = "%") => (v === null ? "n/a" : `${v}${unit}`);
const signed = (v: number) => (v > 0 ? `+${v}` : `${v}`);
const from = (v: number | null) => (v === null ? "" : ` (from ${v}%)`);
const wrap = { whiteSpace: "normal" as const, minWidth: 220 };
const Links = ({ urls }: { urls: string[] }) => (
  <>{urls.map((u, i) => <a key={u} href={u} target="_blank" rel="noreferrer" style={{ marginRight: 8 }}>Source {i + 1}</a>)}</>
);

export default function MacroBrief() {
  const { user } = useAuth();
  const { data, error } = useApi<Brief>("/brief");
  return (
    <Page title="Macro Brief" subtitle="Eight central banks, market mood and the three widest policy divergences."
      data={user === null ? undefined : data} error={user === null ? "Log in to read the macro brief." : error}>
      {data && (
        <>
          <Notice tone={data.stale ? "bad" : "warn"}>
            Manual research snapshot dated {day(data.as_of)} ({data.age_days} days old), separate from the site&apos;s live or demo data.
            {data.stale && " It is out of date: update brief.json before using it."}
          </Notice>

          <Card title="Central banks" wide>
            <div style={{ overflowX: "auto" }}>
              <table>
                <thead><tr><th>Bank</th><th>Score</th><th>Current rate</th><th>Latest inflation</th><th>Latest unemployment</th><th>Guidance</th><th>Market pricing</th></tr></thead>
                <tbody>
                  {data.banks.map((b) => (
                    <tr key={b.currency}>
                      <td><b>{b.bank}</b><br /><span className="muted">{b.currency}</span></td>
                      <td><b style={{ color: b.score > 0 ? "var(--good)" : b.score < 0 ? "var(--bad)" : "var(--mid)" }}>{signed(b.score)}</b></td>
                      <td>{b.rate}</td>
                      <td>{b.inflation.headline}%{from(b.inflation.headline_previous)}<br />
                        <span className="muted">{b.inflation.core_label} {num(b.inflation.core)} · {b.inflation.monthly_label} {num(b.inflation.monthly)}</span></td>
                      <td>{b.labour.unemployment}%{from(b.labour.unemployment_previous)}<br />
                        <span className="muted">Jobs {b.labour.jobs_added === null ? "n/a" : b.labour.jobs_added.toLocaleString("en-US")}</span></td>
                      <td style={wrap}>{b.guidance}</td>
                      <td>{signed(b.pricing_bps_2027)} bp by end-2027<br /><span className="muted">next: {b.pricing_next}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="muted">Score = guidance (−2 to +2, analyst reading) + pricing (−2 to +2) + data (−1 to +1). It is not a probability. <a href={data.pricing_source} target="_blank" rel="noreferrer">Pricing source</a></p>
          </Card>

          <Card title="Top 3 divergences" wide>
            <div style={{ overflowX: "auto" }}>
              <table>
                <thead><tr><th>Pair</th><th>Bias</th><th>Gap</th><th>Trend</th><th>Reason</th><th>Key event</th></tr></thead>
                <tbody>
                  {data.top_pairs.map((p) => (
                    <tr key={p.pair}>
                      <td><PairLink pair={p.pair} /></td>
                      <td><Badge value={p.bias} /></td>
                      <td>{p.gap.toFixed(1)}</td>
                      <td>{p.gap_trend}</td>
                      <td style={{ ...wrap, minWidth: 320 }}>{p.reason}</td>
                      <td>{p.event ? <>{p.event.name}<br /><span className="muted">{day(p.event.date)}</span></> : "No dated event"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="muted">The bias follows the direction of policy, not the current rate level, so it can cost carry to hold. Research information, not investment advice.</p>
          </Card>

          <Card title="Market mood" wide>
            <p><Badge value={data.mood.regime} /> {data.mood.message}</p>
            <ul>{data.mood.evidence.map((e) => <li key={e}>{e}</li>)}</ul>
            <Links urls={data.mood.sources} />
          </Card>

          <div className="grid">
            {data.banks.map((b) => (
              <Card key={b.currency} title={`${b.bank} · ${b.currency}`}>
                <p>Inflation ({b.inflation.period}): <b>{b.inflation_state}</b><br />Labour ({b.labour.period}): <b>{b.labour_state}</b></p>
                {b.labour.note && <p className="muted">{b.labour.note}</p>}
                <blockquote style={{ margin: "8px 0", paddingLeft: 10, borderLeft: "3px solid var(--line)" }}>“{b.quote}”</blockquote>
                <p className="muted">Score: guidance {signed(b.parts.guidance)}, pricing {signed(b.parts.pricing)}, data {signed(b.parts.data)}. Tone: {b.trend_reason}</p>
                <Links urls={b.sources} />
              </Card>
            ))}
          </div>
        </>
      )}
    </Page>
  );
}
