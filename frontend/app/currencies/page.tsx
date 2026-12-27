"use client";
import { useState } from "react";
import Chart, { COLORS } from "@/components/chart";
import Rrg from "@/components/rrg";
import { Badge, Card, Page, ScoreBar, SignInPrompt, Table } from "@/components/ui";
import { useApi } from "@/lib/api";

export default function Currencies() {
  const { data, error } = useApi("/currencies");
  const [picked, setPicked] = useState("");
  const current = data?.scores.find((s: any) => s.currency === picked) || data?.scores[0];
  const full = data && !data.limited;
  const badge = (k: string) => ({ key: k, label: "", render: (r: any) => <Badge value={r[k]} /> });
  const bar = (key: string, label: string) => ({ key, label, render: (r: any) => <ScoreBar value={r[key]} /> });

  return (
    <Page title="Currency Strength" subtitle="Eight major currencies scored from 0 to 100." data={data} error={error}>
      {data && (
        <>
          {data.limited && <SignInPrompt what="components, history and explanations" />}
          <Card>
            <Table rows={data.scores} columns={[
              { key: "currency", label: "Currency", render: (r: any) => <button className="link" onClick={() => setPicked(r.currency)}>{r.currency} · {r.name}</button> },
              bar("total", "Total"),
              ...(full ? [bar("macro", "Macro"), bar("monetary", "Monetary"), bar("sentiment", "Sentiment")] : []),
              { ...badge("classification"), label: "Overall" },
              ...(full ? [{ ...badge("fundamental_classification"), label: "Fundamental" }, { ...badge("momentum"), label: "Momentum" }, { ...badge("cycle"), label: "Cycle" }] : []),
            ]} />
          </Card>
          {full && current && (
            <>
              <Rrg />
              <Card title={`Why ${current.currency}?`}>
                <p>{current.details.explanation}</p>
                <p className="muted">Data coverage {(current.coverage * 100).toFixed(0)}% · model {current.model_version}</p>
                <div className="grid">
                  {["macro", "monetary", "sentiment"].map((k) => (
                    <div key={k}>
                      <h3>{k[0].toUpperCase() + k.slice(1)}</h3>
                      <Table rows={current.details[k] || []} columns={[
                        { key: "label", label: "Factor" },
                        { key: "value", label: "Value", render: (f: any) => `${f.value} ${f.unit}` },
                        { key: "score", label: "Score" },
                      ]} />
                    </div>
                  ))}
                </div>
              </Card>
              <Card title="Total score over time">
                <Chart lines={data.scores.map((s: any, i: number) => ({
                  name: s.currency, color: COLORS[i],
                  points: data.history.filter((h: any) => h.currency === s.currency).map((h: any) => ({ day: h.day, value: h.total })),
                }))} height={340} />
              </Card>
            </>
          )}
        </>
      )}
    </Page>
  );
}
