"use client";
import { useState } from "react";
import { Card, Notice } from "@/components/ui";
import { api } from "@/lib/api";
import { teUrl } from "@/lib/te";

const COUNTRIES = [["USD", "United States"], ["EUR", "Euro Area"], ["GBP", "United Kingdom"], ["JPY", "Japan"],
  ["CHF", "Switzerland"], ["CAD", "Canada"], ["AUD", "Australia"], ["NZD", "New Zealand"]];

type Row = { code: string; label: string; value: number; previous: number; period: string };
type Result = { rows: Row[]; saved: number; demo: boolean; approved: boolean };

export default function PasteImport() {
  const [currency, setCurrency] = useState("USD");
  const [text, setText] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function send(save: boolean) {
    setBusy(true);
    setMessage("");
    try {
      const r = await api<Result>("/admin/paste", "POST", { currency, text, save });
      setResult(r);
      if (save) {
        await api("/admin/recalculate", "POST");
        setMessage(`${r.saved} indicators saved.${r.approved ? "" : " They remain admin-only and are excluded from public scoring because this paste is licensed for private use."}`);
      }
    } catch (e) {
      setResult(null);
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Paste indicators (private use)">
      {message && <Notice tone={result ? "good" : "bad"}>{message}</Notice>}
      <p><select aria-label="Country" value={currency} onChange={(e) => { setCurrency(e.target.value); setResult(null); setText(""); }}>
        {COUNTRIES.map(([c, n]) => <option key={c} value={c}>{n} ({c})</option>)}
      </select></p>
      <p><textarea aria-label="Copied table" rows={8} style={{ width: "100%" }} value={text}
        placeholder="Copy the indicator table of the country page, then paste it here (Ctrl+V)."
        onChange={(e) => { setText(e.target.value); setResult(null); }} /></p>
      <button type="button" disabled={busy || !text.trim()} onClick={() => send(false)}>Check</button>
      {result && (
        <>
          <table>
            <thead><tr><th>Indicator</th><th>Last</th><th>Previous</th><th>Period</th></tr></thead>
            <tbody>
              {result.rows.map((r) => (
                <tr key={r.label}>
                  <td><a href={teUrl(currency, r.code)!} target="_blank" rel="noreferrer">{r.label} ↗</a>
                    {r.code === "policy_rate" && currency === "EUR" && <><br /><span className="muted">Main refinancing rate, not the deposit rate</span></>}</td><td>{r.value}</td><td>{r.previous}</td><td>{r.period.slice(0, 7)}</td></tr>
              ))}
            </tbody>
          </table>
          {result.demo
            ? <Notice>Demo data is loaded: saving is blocked so that real and fictional figures never mix.</Notice>
            : <p><button type="button" disabled={busy} onClick={() => send(true)}>Confirm and save</button></p>}
        </>
      )}
    </Card>
  );
}
