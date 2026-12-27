"use client";
import { useState } from "react";
import Chart, { COLORS } from "@/components/chart";
import { Card, Page, Table } from "@/components/ui";
import { day, fmt, signed, useApi } from "@/lib/api";

export default function Yields() {
  const [currency, setCurrency] = useState("USD");
  const { data, error } = useApi(`/yields?currency=${currency}`);
  const cols = (k: "y2" | "y10", label: string) => [
    { key: k, label: `${label} %`, sort: (r: any) => r[k]?.value ?? null, render: (r: any) => fmt(r[k]?.value, 2) },
    { key: `${k}d`, label: "1D bp", sort: (r: any) => r[k]?.daily_bp ?? null, render: (r: any) => signed(r[k]?.daily_bp) },
    { key: `${k}w`, label: "1W bp", sort: (r: any) => r[k]?.weekly_bp ?? null, render: (r: any) => signed(r[k]?.weekly_bp) },
  ];
  return (
    <Page title="Bond Yields" subtitle="Sovereign 2-year and 10-year yields." data={data} error={error}>
      {data && (
        <>
          <Card>
            <Table rows={data.rows} columns={[
              { key: "currency", label: "Currency", render: (r: any) => <button className="link" onClick={() => setCurrency(r.currency)}>{r.currency}</button> },
              ...cols("y2", "2Y"), ...cols("y10", "10Y"),
              { key: "spread_bp", label: "10Y−2Y bp", render: (r: any) => signed(r.spread_bp, 0) },
              { key: "date", label: "Observed", render: (r: any) => day(r.y2?.day) },
            ]} />
          </Card>
          <Card title={`${data.currency} history`}>
            <Chart lines={[
              { name: "2Y", color: COLORS[0], points: data.history_2y },
              { name: "10Y", color: COLORS[1], points: data.history_10y },
            ]} />
          </Card>
          <Card title="Why yields matter in FX">
            <p>Capital tends to move toward the currency offering the higher expected return. The 2-year yield mostly reflects expected policy rates, so a widening 2-year differential in favour of the base currency usually supports a pair. The 10-year adds growth and inflation expectations. A yield rise driven by fiscal stress can weaken a currency, so read the differential together with the other factors.</p>
          </Card>
        </>
      )}
    </Page>
  );
}
