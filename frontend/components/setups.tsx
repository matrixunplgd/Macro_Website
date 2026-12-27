"use client";
import { api, pairName, stamp } from "@/lib/api";
import { useAuth } from "./shell";
import { Badge, Card, PairLink, Ring } from "./ui";

export default function SetupCard({ setup: s, onChange }: { setup: any; onChange?: () => void }) {
  const { user } = useAuth();
  const snap = s.snapshot;
  const admin = user?.role === "admin";
  const act = (action: string) => api(`/admin/setups/${s.id}/${action}`, "POST").then(() => onChange?.()).catch((e) => alert(e.message));
  if (!snap)
    return <Card title={pairName(s.pair)}><p><Badge value={s.direction} /> · {s.adjusted.toFixed(0)}/100</p></Card>;
  return (
    <Card title={`${pairName(s.pair)}${s.demo ? " · DEMO" : ""}`}>
      <div className="setup-head"><Ring value={s.adjusted} tone={s.direction} /><p><Badge value={s.direction} /> <Badge value={s.status} /> {s.result && <Badge value={s.result} />}</p></div>
      <p>Adjusted score <b>{s.adjusted.toFixed(0)}/100</b> · fundamental {s.fundamental.toFixed(0)} · event risk <Badge value={snap.event_risk} /></p>
      <p className="muted">{s.session} session · created {stamp(s.created_at)} · expires {stamp(s.expires_at)} · horizon {snap.horizon}</p>
      <h3>Main reasons</h3>
      <ul>{(snap.positive || []).map((r: string) => <li key={r}>{r}</li>)}</ul>
      {snap.risks?.length > 0 && <><h3>Risks</h3><ul>{snap.risks.map((r: string) => <li key={r}>{r}</li>)}</ul></>}
      {snap.invalidation?.length > 0 && <><h3>Invalidation conditions</h3><ul>{snap.invalidation.map((r: string) => <li key={r}>{r}</li>)}</ul></>}
      {s.entry_price && <p className="muted">Entry reference {s.entry_price}{s.exit_price ? ` · exit reference ${s.exit_price}` : ""}</p>}
      {s.history && <details><summary>History</summary><ul>{s.history.map((h: any, i: number) => <li key={i}>{stamp(h.at)} · {h.status} · {h.note}</li>)}</ul></details>}
      <p><PairLink pair={s.pair} /> — open the current analysis</p>
      {admin && s.status === "Pending review" && <div className="filters"><button onClick={() => act("approve")}>Approve</button><button onClick={() => act("reject")}>Reject</button></div>}
      {admin && s.status === "Invalidated" && <button onClick={() => confirm("Allow the scanner to open this opportunity again?") && act("allow-reentry")}>Allow re-entry</button>}
    </Card>
  );
}
