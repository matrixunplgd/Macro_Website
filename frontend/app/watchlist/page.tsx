"use client";
import { useState } from "react";
import { Private } from "@/components/shell";
import { Badge, Card, Page, PairLink, Table } from "@/components/ui";
import { api, day, pairName, signed, useApi } from "@/lib/api";

function Watchlist() {
  const { data, error, reload } = useApi("/me/watchlist");
  const saved = useApi<any[]>("/me/saved");
  const [pick, setPick] = useState("EURUSD");
  const toggle = (pair: string, mine: boolean) => api(`/me/watchlist/${pair}`, mine ? "DELETE" : "PUT").then(reload);
  const columns = [
    { key: "pair", label: "Pair", render: (r: any) => <PairLink pair={r.pair} /> },
    { key: "score", label: "Score", render: (r: any) => r.score?.toFixed(0) ?? "No data" },
    { key: "direction", label: "Direction", render: (r: any) => <Badge value={r.direction} /> },
    { key: "distance", label: "Points to 70" },
    { key: "updated", label: "Updated", render: (r: any) => day(r.updated) },
    { key: "events", label: "Upcoming events", render: (r: any) => (r.events.length ? <details><summary>{r.events.length}</summary>{r.events.map((e: string) => <div key={e}>{e}</div>)}</details> : "None") },
    { key: "reason", label: "Why it is not a setup" },
    { key: "mine", label: "My list", render: (r: any) => <button onClick={() => toggle(r.pair, r.mine)}>{r.mine ? "Remove" : "Add"}</button> },
  ];
  return (
    <Page title="Watchlist" subtitle="Pairs to monitor." data={data} error={error}>
      {data && (
        <>
          <Card title="My watchlist">
            <div className="filters">
              <select value={pick} onChange={(e) => setPick(e.target.value)} aria-label="Pair">{data.pairs.map((p: string) => <option key={p} value={p}>{pairName(p)}</option>)}</select>
              <button onClick={() => toggle(pick, false)}>Add pair</button>
            </div>
            <Table rows={data.mine} columns={columns} empty="You have not added any pair." />
          </Card>
          <Card title="Below threshold (automatic)"><Table rows={data.below} columns={columns} /></Card>
          <Card title="Saved analyses">
            <Table rows={saved.data || []} empty="No saved analysis." columns={[
              { key: "pair", label: "Pair", render: (r: any) => <PairLink pair={r.pair} /> },
              { key: "saved_at", label: "Saved", render: (r: any) => day(r.saved_at) },
              { key: "direction", label: "Direction then", render: (r: any) => <Badge value={r.direction} /> },
              { key: "differential", label: "Gap then", render: (r: any) => signed(r.differential) },
              { key: "id", label: "", render: (r: any) => <button onClick={() => api(`/me/saved/${r.id}`, "DELETE").then(saved.reload)}>Delete</button> },
            ]} />
          </Card>
        </>
      )}
    </Page>
  );
}

export default () => <Private><Watchlist /></Private>;
