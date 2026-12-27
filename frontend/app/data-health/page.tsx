"use client";
import { useApi, stamp, day } from "@/lib/api";
import { Badge, Card, Notice, Page, Table } from "@/components/ui";

export default function DataHealth() {
  const { data, error } = useApi("/status");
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
        <Card title="Approved sources">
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
