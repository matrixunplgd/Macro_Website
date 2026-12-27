"use client";
import { Card, Page, Table } from "@/components/ui";
import { day, fmt, useApi } from "@/lib/api";

export default function RatePricing() {
  const { data, error } = useApi<any>("/rate-pricing");
  const probability = (key: string, label: string) => ({
    key, label,
    sort: (r: any) => r[key]?.value ?? null,
    render: (r: any) => r[key] ? `${fmt(r[key].value * 100, 0)}% · ${day(r[key].day)}` : "No active market",
  });
  return (
    <Page title="Market-implied rate pricing" subtitle="Prediction-market odds are a supplementary crowd signal, not OIS forwards or central-bank forecasts." data={data} error={error}>
      {data && (
        <>
          <div className="grid">
            <Card title="Coverage">
              <strong>{data.coverage}/8 currencies</strong>
              <p className="muted">Currencies with at least one parsed, active rate-decision market.</p>
            </Card>
            <Card title="Method">
              <p>{data.method}</p>
              <p className="muted">Snapshot: {new Date(data.as_of).toLocaleString("en-GB", { timeZone: "UTC" })} UTC</p>
            </Card>
          </div>
          <Card title="Next rate-decision markets">
            <Table rows={data.rows} empty="No Polymarket feed is connected. Automated ingestion is disabled pending written data-use permission." columns={[
              { key: "currency", label: "Currency" },
              probability("hike_probability", "Hike odds"),
              probability("hold_probability", "Hold odds"),
              probability("cut_probability", "Cut odds"),
              { key: "liquidity", label: "Liquidity", render: (r: any) => r.liquidity ? fmt(r.liquidity.value, 0) : "No data" },
            ]} />
            <p className="muted">{data.note}</p>
          </Card>
          <Card title="Cross-checks">
            <p><a href="https://polymarket.com/economy" target="_blank" rel="noreferrer">Polymarket Economy</a> · prediction-market prices and liquidity.</p>
            <p><a href="https://rateprobability.com/central-banks/" target="_blank" rel="noreferrer">RateProbability</a> · OIS-derived meeting probabilities and implied policy paths.</p>
            <p><a href="https://docs.tradingeconomics.com/get_started/" target="_blank" rel="noreferrer">Trading Economics API</a> · broad macro history and calendar; paid API access.</p>
          </Card>
          <div className="notice warn">Polymarket automated ingestion is currently disabled pending written permission under its terms. Do not average prediction-market odds with OIS pricing. Missing values are unknown, not zero. No Polymarket values affect currency or pair scores.</div>
        </>
      )}
    </Page>
  );
}
