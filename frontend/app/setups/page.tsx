"use client";
import { useState } from "react";
import SetupCard from "@/components/setups";
import { Private, useAuth } from "@/components/shell";
import { Page } from "@/components/ui";
import { useApi } from "@/lib/api";

function List() {
  const [status, setStatus] = useState("");
  const { user } = useAuth();
  const { data, error, reload } = useApi(`/setups?status=${encodeURIComponent(status)}`);
  const states = ["Active", "Completed", "Expired", "Invalidated", ...(user?.role === "admin" ? ["Pending review"] : [])];
  return (
    <Page title="Setups" subtitle="Active and past signals, kept visible for 90 days." data={data} error={error}>
      <div className="filters">
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
          <option value="">All statuses</option>{states.map((s) => <option key={s}>{s}</option>)}
        </select>
      </div>
      <div className="grid">{data?.setups.map((s: any) => <SetupCard key={s.id} setup={s} onChange={reload} />)}</div>
      {data?.setups.length === 0 && <p className="muted">No setup.</p>}
    </Page>
  );
}

export default () => <Private><List /></Private>;
