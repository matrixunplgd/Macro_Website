"use client";
import { FormEvent, useEffect, useState } from "react";
import PasteImport from "@/components/paste-import";
import { Private, useAuth } from "@/components/shell";
import { Card, Notice, Page } from "@/components/ui";
import { api, useApi } from "@/lib/api";

const WIDGETS = [["setups", "Best opportunities"], ["events", "Next releases"], ["policy", "Policy changes"], ["yields", "Yield moves"], ["bias", "Bias changes"]];
const TABLES = ["observations", "series", "events", "bank_updates"];

function Settings() {
  const { data, error, reload } = useApi("/me/settings");
  const { user } = useAuth();
  const { data: sourceStatus, reload: reloadSources } = useApi("/status");
  const [prefs, setPrefs] = useState<any>(null);
  const [message, setMessage] = useState("");
  const [command, setCommand] = useState("");
  useEffect(() => { if (data) setPrefs(data.preferences); }, [data]);
  const act = (p: Promise<any>, ok: string) => p.then(() => setMessage(ok)).catch((e) => setMessage(e.message));

  const toggle = (kind: string, channel: string) => {
    const list: string[] = prefs.alerts[kind];
    setPrefs({ ...prefs, alerts: { ...prefs.alerts, [kind]: list.includes(channel) ? list.filter((c) => c !== channel) : [...list, channel] } });
  };
  const toggleWidget = (key: string) => {
    const hidden: string[] = prefs.dashboard.hidden;
    setPrefs({ ...prefs, dashboard: { hidden: hidden.includes(key) ? hidden.filter((k) => k !== key) : [...hidden, key] } });
  };

  const submit = (path: string, ok: string) => (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    act(api(path, "PUT", Object.fromEntries(new FormData(form))), ok);
  };

  function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    api(`/admin/import/${form.get("table")}`, "POST", form)
      .then((r) => api("/admin/recalculate", "POST").then(() =>
        setMessage(`${r.imported} rows imported.${r.approved ? "" : " They stay hidden until the 'manual' source is approved."}`)))
      .catch((err) => setMessage(err.message));
  }

  return (
    <Page title="Settings" subtitle="Profile, notifications and preferences." data={data && prefs} error={error}>
      {data && prefs && (
        <>
          {message && <Notice tone="good">{message}</Notice>}
          <div className="grid">
            <Card title="Profile">
              <p className="muted">{data.email}</p>
              <form onSubmit={submit("/me/profile", "Profile saved")}>
                <label>Name<input name="name" defaultValue={data.name} maxLength={80} /></label>
                <button>Save profile</button>
              </form>
              <h3>Change password</h3>
              <form onSubmit={submit("/me/password", "Password changed")}>
                <label>Current password<input name="current" type="password" required /></label>
                <label>New password<input name="new" type="password" minLength={10} required /></label>
                <button>Change password</button>
              </form>
            </Card>
            <Card title="Notifications">
              <table>
                <thead><tr><th>Type</th>{data.channels.map((c: string) => <th key={c}>{c}</th>)}</tr></thead>
                <tbody>
                  {data.kinds.map((k: string) => (
                    <tr key={k}><td>{k.replaceAll("_", " ")}</td>{data.channels.map((c: string) => (
                      <td key={c}><input type="checkbox" aria-label={`${k} ${c}`} checked={prefs.alerts[k].includes(c)} onChange={() => toggle(k, c)} /></td>
                    ))}</tr>
                  ))}
                </tbody>
              </table>
              <h3>Telegram</h3>
              <p className="muted">{data.telegram_linked ? "Account linked." : "Not linked."}</p>
              <button onClick={() => api("/me/telegram", "POST").then((r) => setCommand(r.command)).catch((e) => setMessage(e.message))}>Get link code</button>
              {command && <p>Send this to the site bot within 15 minutes: <code>{command}</code> <button className="link" onClick={reload}>Check</button></p>}
            </Card>
            <Card title="Setup and dashboard preferences">
              <label>Notify new setups from score <input type="number" min={0} max={100} value={prefs.setups.min_score} onChange={(e) => setPrefs({ ...prefs, setups: { ...prefs.setups, min_score: +e.target.value } })} /></label>
              <p><label className="check"><input type="checkbox" checked={prefs.setups.watchlist_only} onChange={(e) => setPrefs({ ...prefs, setups: { ...prefs.setups, watchlist_only: e.target.checked } })} />Only pair alerts for my watchlist</label></p>
              <h3>Dashboard blocks</h3>
              {WIDGETS.map(([k, label]) => <label key={k} className="check"><input type="checkbox" checked={!prefs.dashboard.hidden.includes(k)} onChange={() => toggleWidget(k)} />{label}</label>)}
              <p><button onClick={() => act(api("/me/settings", "PUT", prefs), "Preferences saved")}>Save preferences</button></p>
            </Card>
            <Card title="Account">
              <button onClick={() => confirm("Delete your account and all your data?") && api("/me/account", "DELETE").then(() => location.assign("/"))}>Delete my account</button>
            </Card>
            {user?.role === "admin" && <PasteImport />}
            {user?.role === "admin" && sourceStatus && (
              <Card title="Source permissions">
                <p className="muted">Review each provider's terms before making its data public and eligible for scoring. Private Trading Economics paste data is permanently restricted to admin-only use.</p>
                {(sourceStatus.sources || []).map((source: any) => (
                  <div key={source.key} className="source-permission">
                    <div><strong>{source.name}</strong><p className="muted">{source.key} · {source.approved ? "Approved for display and scoring" : "Hidden from visitors and scoring"}</p>
                      {source.terms_url && <a href={source.terms_url} target="_blank" rel="noreferrer">Review provider terms ↗</a>}
                    </div>
                    {source.key === "te_private" ? <span className="muted">Private use only</span> : (
                      <button type="button" className={source.approved ? "secondary" : ""} onClick={() => {
                        const next = !source.approved;
                        if (!confirm(next ? "Have you reviewed the provider terms and confirmed public redistribution is permitted?" : "Hide this source from visitors and scoring?")) return;
                        api(`/admin/sources/${source.key}/approval`, "POST", { approved: next })
                          .then(() => { reloadSources(); setMessage(next ? "Source approved." : "Source hidden."); })
                          .catch((e) => setMessage(e.message));
                      }}>{source.approved ? "Revoke approval" : "Approve source"}</button>
                    )}
                  </div>
                ))}
              </Card>
            )}
            {user?.role === "admin" && (
              <Card title="Administration: CSV import">
                <form onSubmit={upload}>
                  <p><select name="table" aria-label="Table">{TABLES.map((t) => <option key={t}>{t}</option>)}</select></p>
                  <p><input type="file" name="file" accept=".csv" required /></p>
                  <button>Import and recalculate</button>
                </form>
                <p className="muted">Column templates are in the project folder data_templates/.</p>
              </Card>
            )}
          </div>
        </>
      )}
    </Page>
  );
}

export default () => <Private><Settings /></Private>;
