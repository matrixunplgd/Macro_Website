"use client";
import { useApi, stamp, day } from "@/lib/api";
import { Badge, Card, Notice, Page, Table } from "@/components/ui";

export default function DataHealth() {
  const { data, error } = useApi("/status");
  const { data: coverage, error: coverageError } = useApi("/coverage");
  const health = data?.data_health;
  const approved = (data?.sources || []).filter((s: any) => s.approved);
  const unapproved = (data?.sources || []).filter((s: any) => !s.approved);
  return (
    <Page title="Data health" subtitle="Collection activity, source permissions and score freshness." data={data} error={error}>
      {data && <>
        <div className="stats">
          <Card><span className="label">Pipeline status</span><h2><Badge value={health?.status === "healthy" ? "Healthy" : health?.status === "waiting" ? "Insufficient data" : "Needs attention"} /></h2></Card>
          <Card><span className="label">Approved sources</span><div className="leader"><strong>{health?.sources_ok ?? 0}/{health?.sources_total ?? 0}</strong></div></Card>
          <Card><span className="label">Latest score date</span><h2>{day(data.scores_day)}</h2><p className="muted">{data.scores_age_days == null ? "No score run yet" : `${data.scores_age_days} calendar days old`}</p></Card>
          <Card><span className="label">Currencies with a valid score</span><div className="leader"><strong>{health?.currencies_scored ?? 0}/{health?.currencies_total ?? 8}</strong></div></Card>
        </div>
        {health?.status !== "healthy" && <Notice tone="warn">The data pipeline is not fully healthy. Scores with insufficient or outdated inputs must not be treated as current signals. Sources that are not approved remain excluded from scoring.</Notice>}
        {coverage && <>
          <Card title="Score readiness by currency">
            <p className="muted">Live calculation using approved observations available as of {day(coverage.as_of)}. This diagnostic does not alter the model or its weights.</p>
            <Table rows={coverage.currencies} columns={[
              { key: "currency", label: "Currency" },
              { key: "score", label: "Total", render: (r: any) => r.score == null ? "Not scoreable" : r.score.toFixed(1) },
              { key: "macro_score", label: "Macro", render: (r: any) => r.macro_score == null ? "—" : r.macro_score.toFixed(1) },
              { key: "monetary_score", label: "Monetary", render: (r: any) => r.monetary_score == null ? "—" : r.monetary_score.toFixed(1) },
              { key: "sentiment_score", label: "Sentiment", render: (r: any) => r.sentiment_score == null ? "—" : r.sentiment_score.toFixed(1) },
              { key: "score_coverage", label: "Coverage", render: (r: any) => `${(r.score_coverage * 100).toFixed(0)}%` },
            ]} />
            <p className="muted">{coverage.scoreable_currencies}/{coverage.currency_count} currencies currently meet the minimum total-coverage threshold ({(coverage.minimum_total_coverage * 100).toFixed(0)}%). Model {coverage.model_version}; weights: macro {coverage.weights_unchanged.macro}, monetary {coverage.weights_unchanged.monetary}, sentiment {coverage.weights_unchanged.sentiment}.</p>
          </Card>
          <Card title="Macro indicator readiness">
            <p className="muted">The scoring engine requires at least 12 monthly or 8 quarterly observations and rejects stale releases. The date shown is the actual recorded publication date.</p>
            <Table rows={coverage.currencies.flatMap((c: any) => c.macro_indicators.map((i: any) => ({ ...i, currency: c.currency })))} columns={[
              { key: "currency", label: "Ccy" },
              { key: "label", label: "Indicator" },
              { key: "history_count", label: "History", render: (r: any) => `${r.history_count}/${r.minimum_history}` },
              { key: "latest_published", label: "Last release", render: (r: any) => day(r.latest_published) },
              { key: "age_days", label: "Age", render: (r: any) => r.age_days == null ? "—" : `${r.age_days}d` },
              { key: "eligible", label: "Status", render: (r: any) => <Badge value={r.eligible ? "Eligible" : r.fresh ? "Building history" : "Missing / stale"} /> },
            ]} />
          </Card>
        </>}
        {coverageError && <Notice tone="warn">Detailed coverage diagnostics are temporarily unavailable.</Notice>}
        <Card title="Approved sources">\n          <p className="muted">BIS policy-rate observations cover USD, EUR, JPY, GBP, CHF, CAD, AUD and NZD. Attribution: Bank for International Settlements (BIS), Central bank policy rates. The BIS does not endorse this application; its statistics are provided without an additional charge to users.</p>
          <Table rows={approved} empty="No source is currently approved for display and scoring." columns={[
            { key: "name", label: "Source" },
            { key: "last_success", label: "Last successful collection", render: (r: any) => stamp(r.last_success) },
            { key: "stale", label: "Freshness", render: (r: any) => <Badge value={r.failing ? "Failed" : r.stale ? "Stale" : "Current"} /> },
            { key: "terms_url", label: "Terms", render: (r: any) => r.terms_url ? <a href={r.terms_url} target="_blank" rel="noreferrer">Review terms ↗</a> : "—" },
          ]} />
        </Card>
        <Card title="Sources not yet approved">
          <p className="muted">These connectors may collect data, but their records are deliberately hidden from scoring until their terms and redistribution permissions have been reviewed.</p>
          <Table rows={unapproved} columns={[
            { key: "name", label: "Source" },
            { key: "last_success", label: "Last successful collection", render: (r: any) => stamp(r.last_success) },
            { key: "failing", label: "Collection", render: (r: any) => <Badge value={r.failing ? "Failed" : r.last_success ? "Collected" : "Not run"} /> },
            { key: "terms_url", label: "Terms", render: (r: any) => r.terms_url ? <a href={r.terms_url} target="_blank" rel="noreferrer">Review terms ↗</a> : "Manual review" },
          ]} />
        </Card>
      </>}
    </Page>
  );
}
