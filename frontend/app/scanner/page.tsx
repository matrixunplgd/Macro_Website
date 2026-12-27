"use client";
import SetupCard from "@/components/setups";
import { Card, Page, SignInPrompt } from "@/components/ui";
import { useApi } from "@/lib/api";

export default function Scanner() {
  const { data, error, reload } = useApi("/setups?status=Active");
  return (
    <Page title="Forex Scanner" subtitle="Fundamental divergences across 28 pairs." data={data} error={error}>
      {data && (
        <>
          <Card title="Selection rules">
            <p>Adjusted score of 70 or more · London or New York session · score gap of 15 points or more · releases and policy consistency taken into account · 2–5 day horizon, 5 days maximum.</p>
          </Card>
          {data.limited && <SignInPrompt what="the full scanner" />}
          {data.setups.length ? (
            <div className="grid">{data.setups.map((s: any) => <SetupCard key={s.id} setup={s} onChange={reload} />)}</div>
          ) : <p className="muted">No pair meets the criteria right now.</p>}
        </>
      )}
    </Page>
  );
}
