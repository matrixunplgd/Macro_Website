"use client";
import Link from "next/link";
import { Private } from "@/components/shell";
import { Card, Page, PairLink, Table } from "@/components/ui";
import { api, stamp, useApi } from "@/lib/api";

function Alerts() {
  const { data, error, reload } = useApi<any[]>("/me/alerts");
  return (
    <Page title="Alerts" subtitle="Notifications on the site." data={data} error={error}>
      <div className="filters">
        <button onClick={() => api("/me/alerts/read", "POST").then(reload)}>Mark all as read</button>
        <Link href="/settings">Choose email and Telegram notifications</Link>
      </div>
      <Card>
        <Table rows={data || []} empty="No alert yet." columns={[
          { key: "at", label: "Time", render: (r) => stamp(r.at) },
          { key: "title", label: "Alert", render: (r) => (r.read ? r.title : <b>● {r.title}</b>) },
          { key: "body", label: "Details" },
          { key: "pair", label: "Pair", render: (r) => (r.pair ? <PairLink pair={r.pair} /> : "—") },
        ]} />
      </Card>
    </Page>
  );
}

export default () => <Private><Alerts /></Private>;
