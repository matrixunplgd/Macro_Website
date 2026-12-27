"use client";
import { Badge, Card, Page, PairLink, SignInPrompt, Table } from "@/components/ui";
import { signed, useApi } from "@/lib/api";

export default function Pairs() {
  const { data, error } = useApi<any[]>("/pairs");
  const full = data?.[0]?.adjusted !== undefined;
  return (
    <Page title="Pair Analysis" subtitle="All 28 pairs. A positive gap favours the base currency." data={data} error={error}>
      {data && !full && <SignInPrompt what="detailed analyses" />}
      <Card>
        <Table rows={data || []} empty="No analysis yet." columns={[
          { key: "pair", label: "Pair", render: (r) => <PairLink pair={r.pair} /> },
          { key: "direction", label: "Bias", render: (r) => <Badge value={r.direction} /> },
          { key: "differential", label: "Score gap", render: (r) => signed(r.differential) },
          ...(full ? [
            { key: "adjusted", label: "Adjusted score", render: (r: any) => r.adjusted?.toFixed(0) ?? "No data" },
            { key: "event_risk", label: "Event risk", render: (r: any) => <Badge value={r.event_risk} /> },
          ] : []),
        ]} />
      </Card>
    </Page>
  );
}
