"use client";
import { Private } from "@/components/shell";
import { Card, Notice, Page, Table } from "@/components/ui";
import { useApi } from "@/lib/api";

const rate = (r: any) => (r.win_rate === null ? "No data" : `${r.win_rate}% (${r.cases} cases)`);
const columns = (label: string) => [
  { key: "key", label },
  { key: "total", label: "Setups" }, { key: "successful", label: "Successful" }, { key: "failed", label: "Failed" },
  { key: "flat", label: "Flat" }, { key: "win_rate", label: "Win rate", render: rate },
];

function Performance() {
  const { data, error } = useApi("/performance");
  return (
    <Page title="Performance & Accuracy" subtitle="Rules are fixed when a setup is created. Results are never edited." data={data} error={error}>
      {data && (
        <>
          {data.demo && <Notice>These results include fictional demo setups.</Notice>}
          <div className="stats">
            {[["Total setups", data.overall.total], ["Successful", data.overall.successful], ["Failed", data.overall.failed], ["Flat", data.overall.flat],
              ["Win rate", rate(data.overall)], ["Still open", data.open], ["Expired, not evaluable", data.expired_unevaluated], ["Average adjusted score", data.average_adjusted ?? "No data"],
            ].map(([label, value]) => <Card key={label}><span className="muted">{label}</span><div className="stat"><b>{value}</b></div></Card>)}
          </div>
          <Card title="Calculation rules">
            <p>Entry is the first daily reference rate after creation; exit is the rate at expiry (or the next rate after an invalidation). Successful: more than 0.25% in the announced direction. Failed: more than 0.25% against it. Otherwise Flat. Win rate = successful ÷ (successful + failed). Invalidated setups stay in the statistics.</p>
          </Card>
          <div className="grid">
            {[["by_month", "Month"], ["by_pair", "Pair"], ["by_currency", "Currency"], ["by_session", "Session"], ["by_direction", "Direction"]].map(([k, label]) => (
              <Card key={k} title={`Accuracy by ${label.toLowerCase()}`}><Table rows={data[k]} columns={columns(label)} /></Card>
            ))}
          </div>
        </>
      )}
    </Page>
  );
}

export default () => <Private><Performance /></Private>;
