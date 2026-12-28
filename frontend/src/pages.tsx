import { FormEvent, useState } from "react";
import { api, run, useData } from "./api";

const Table = ({ head, rows }: { head: string[]; rows: React.ReactNode[][] }) => (
  <div className="overflow-x-auto"><table><thead><tr>{head.map(h => <th key={h}>{h}</th>)}</tr></thead>
    <tbody>{rows.length ? rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)
      : <tr><td colSpan={head.length}>Nothing here yet.</td></tr>}</tbody></table></div>
);
const Err = ({ e }: { e: string }) => e ? <p role="alert" className="text-red-700">{e}</p> : null;

export function Dashboard() {
  const { data, error, load } = useData<any>("/stats", { campaigns: [], sent_last_24h_by_sender: {} });
  const senders = useData<any[]>("/senders", []);
  const act = (id: number, a: string) => {
    if (confirm(`${a} campaign ${id}?`)) run(async () => { await api(`/campaigns/${id}/${a}`, "POST"); await load(); }, "Done");
  };
  return <><Err e={error} />
    <h2>Campaigns</h2>
    <Table head={["Name", "Status", "Sent", "Pending", "Failed", "Progress", "Actions"]} rows={data.campaigns.map((c: any) => {
      const n = c.counts, total = Object.values<number>(n).reduce((a, b) => a + b, 0);
      const actions = ({ draft: ["start", "cancel"], running: ["pause", "cancel"], paused: ["resume", "cancel"] } as any)[c.status] ?? [];
      return [c.name, c.status, n.sent ?? 0, (n.pending ?? 0) + (n.sending ?? 0), (n.failed ?? 0) + (n.uncertain ?? 0),
        <progress max={total || 1} value={n.sent ?? 0} />,
        <div className="flex gap-1">{actions.map((a: string) => <button key={a} onClick={() => act(c.id, a)}>{a}</button>)}</div>];
    })} />
    <h2>Mailboxes, last 24 hours</h2>
    <Table head={["Email", "Status", "Sent", "Your limit", "Remaining"]} rows={senders.data.map(s => {
      const sent = data.sent_last_24h_by_sender[s.id] ?? 0, cap = Math.min(s.daily_target, s.verified_limit);
      return [s.email, s.enabled ? s.status : "disabled", sent, cap, Math.max(cap - sent, 0)];
    })} />
  </>;
}

export function Senders() {
  const { data, error, load } = useData<any[]>("/senders", []);
  const [mode, setMode] = useState("465");
  const add = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const form = e.currentTarget, v = Object.fromEntries(new FormData(form));
    run(async () => { await api("/senders", "POST", { ...v, port: Number(mode), security: mode === "465" ? "ssl" : "starttls" });
      form.reset(); await load(); }, "Added. Now test the connection.");
  };
  const test = (id: number) => {
    const to = prompt("Send a test email to (leave empty to only check login):"); if (to === null) return;
    run(async () => { const r = await api(`/senders/${id}/test${to ? "?send_to=" + encodeURIComponent(to) : ""}`, "POST");
      await load(); if (r.status !== "connected") throw new Error(r.last_error); }, "Connection works");
  };
  return <><Err e={error} />
    <form onSubmit={add} className="grid gap-2 sm:grid-cols-2">
      <input name="name" placeholder="Sender name (optional)" /><input name="email" type="email" placeholder="Email address" required />
      <input name="password" type="password" placeholder="Mailbox password" autoComplete="new-password" required />
      <input name="username" placeholder="Username (defaults to email)" />
      <input name="host" defaultValue="smtp.hostinger.com" required />
      <select value={mode} onChange={e => setMode(e.target.value)}><option value="465">465 SSL</option><option value="587">587 STARTTLS</option></select>
      <label>Your plan's daily limit<input name="verified_limit" type="number" min="1" required /></label>
      <label>Daily target<input name="daily_target" type="number" min="1" defaultValue="500" /></label>
      <label>Seconds between emails<input name="interval_seconds" type="number" min="30" defaultValue="90" /></label>
      <button className="self-end">Add mailbox</button>
    </form>
    <h2>Mailboxes</h2>
    <Table head={["ID", "Email", "Status", "Last error", "Actions"]} rows={data.map(s => [s.id, s.email, s.enabled ? s.status : "disabled", s.last_error,
      <div className="flex gap-1"><button onClick={() => test(s.id)}>Test</button>
        <button onClick={() => run(async () => { await api(`/senders/${s.id}/enabled?value=${!s.enabled}`, "POST"); await load(); })}>{s.enabled ? "Disable" : "Enable"}</button></div>])} />
  </>;
}

const blank = { id: 0, name: "", subject: "", body: "", active: true };
export function Templates() {
  const { data, error, load } = useData<any[]>("/templates", []);
  const [t, setT] = useState(blank);
  const save = (e: FormEvent) => { e.preventDefault(); const { id, ...v } = t;
    run(async () => { await api(id ? `/templates/${id}` : "/templates", id ? "PUT" : "POST", v); setT(blank); await load(); }); };
  return <><Err e={error} />
    <form onSubmit={save} className="grid gap-2">
      <input placeholder="Template name" value={t.name} onChange={e => setT({ ...t, name: e.target.value })} required />
      <input placeholder="Subject" value={t.subject} onChange={e => setT({ ...t, subject: e.target.value })} required />
      <textarea rows={8} placeholder="Email body (plain text)" value={t.body} onChange={e => setT({ ...t, body: e.target.value })} required />
      <label><input type="checkbox" checked={t.active} onChange={e => setT({ ...t, active: e.target.checked })} /> Active</label>
      <div className="flex gap-2"><button>{t.id ? "Save changes" : "Add template"}</button>
        {t.id > 0 && <button type="button" onClick={() => setT(blank)}>Stop editing</button>}</div>
    </form>
    <h2>Templates ({data.length} of 10)</h2>
    <Table head={["Name", "Subject", "Active", "Actions"]} rows={data.map(x => [x.name, x.subject, x.active ? "Yes" : "No",
      <div className="flex gap-1"><button onClick={() => setT(x)}>Edit</button>
        <button onClick={() => confirm("Delete this template?") && run(async () => { await api(`/templates/${x.id}`, "DELETE"); await load(); }, "Deleted")}>Delete</button></div>])} />
  </>;
}

export function NewCampaign() {
  const senders = useData<any[]>("/senders", []);
  const [preview, setPreview] = useState<any>(null);
  const [ids, setIds] = useState<number[]>([]);
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const form = e.currentTarget, f = new FormData(form);
    if (!(f.get("file") as File).name) f.delete("file");
    const create = (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "create";
    if (!create) return void api("/recipients/preview", "POST", f).then(setPreview).catch(x => alert(x.message));
    f.set("sender_ids", ids.join(",")); f.set("recipients_opted_in", String(f.has("recipients_opted_in")));
    if (confirm("Create this campaign?")) run(async () => { await api("/campaigns", "POST", f); form.reset(); setPreview(null); setIds([]); },
      "Draft created. Start it from the dashboard.");
  };
  return <form onSubmit={submit} onChange={e => { if ((e.target as HTMLInputElement).type !== "checkbox") setPreview(null); }} className="grid gap-2">
    <input name="name" placeholder="Campaign name" />
    <textarea name="emails" rows={5} placeholder="Paste addresses, one per line or comma-separated" />
    <label>CSV or Excel file<input name="file" type="file" accept=".csv,.xlsx" /></label>
    <input name="sheet" placeholder="Excel sheet name (blank = first sheet)" />
    <label>Email column header<input name="column" defaultValue="email" /></label>
    <fieldset><legend>Send from</legend>{senders.data.map(s => <label key={s.id} className="mr-4"><input type="checkbox"
      checked={ids.includes(s.id)} onChange={e => setIds(e.target.checked ? [...ids, s.id] : ids.filter(i => i !== s.id))} /> {s.email}</label>)}</fieldset>
    <label><input type="checkbox" name="recipients_opted_in" /> Every recipient opted in to receive email from me</label>
    <div className="flex gap-2"><button value="preview">Preview recipients</button><button value="create" disabled={!preview || !ids.length}>Create campaign</button></div>
    {preview && <div><p>{preview.valid_count} valid, {preview.invalid.length} invalid, {preview.duplicates.length} duplicate, {preview.suppressed.length} suppressed</p>
      <Table head={["Result", "Addresses"]} rows={["valid", "invalid", "duplicates", "suppressed"].map(k => [k, <div className="max-h-40 overflow-auto break-all">{preview[k].join(", ")}</div>])} /></div>}
  </form>;
}

export function Logs() {
  const [status, setStatus] = useState(""), [page, setPage] = useState(1);
  const { data, error } = useData<any[]>(`/emails?page=${page}${status ? "&status=" + status : ""}`, []);
  const block = () => { const a = prompt("Address to never email again:");
    if (a) run(() => api(`/suppressions?address=${encodeURIComponent(a)}`, "POST"), "Suppressed"); };
  return <><Err e={error} />
    <div className="mb-2 flex gap-2"><select value={status} onChange={e => { setStatus(e.target.value); setPage(1); }}>
      <option value="">All statuses</option>{["pending", "sending", "sent", "failed", "uncertain", "skipped", "cancelled"].map(s => <option key={s}>{s}</option>)}</select>
      <button onClick={block}>Suppress address</button></div>
    <Table head={["Recipient", "Campaign", "Template", "Mailbox", "Status", "Tries", "Sent", "Error"]}
      rows={data.map(e => [e.address, e.campaign_id, e.template_id, e.sender_id, e.status === "sent" ? "accepted by SMTP" : e.status, e.attempts,
        e.sent_at && new Date(e.sent_at).toLocaleString(), e.error])} />
    <div className="mt-2 flex gap-2"><button disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
      <button disabled={data.length < 100} onClick={() => setPage(page + 1)}>Next</button></div>
  </>;
}
