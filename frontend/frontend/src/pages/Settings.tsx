import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useToast } from '../components/Toast'
import { Badge, Button, Card, ConfirmDialog, EmptyState, ErrorBanner, Notice, PageHeader, PageLoader, Pagination, SearchBox, SelectInput, TableCard, TextArea, TextInput } from '../components/ui'
import { useDebounced, useFetch } from '../hooks/useFetch'
import { formatDateTime, humanise } from '../lib/format'
import { api, ApiError } from '../services/api'
import type { AuditEntry, Page, SuppressionEntry } from '../types'

export function Settings() {
  return (
    <>
      <PageHeader title="Settings" subtitle="Defaults, the do-not-contact list and your account." />
      <div className="space-y-6">
        <GeneralSettings />
        <Suppression />
        <ChangePassword />
        <AuditLog />
      </div>
    </>
  )
}

const LABELS: Record<string, { label: string; hint: string; type?: string }> = {
  default_timezone: { label: 'Default timezone', hint: 'Used for new sender accounts (daily counters reset at local midnight). Example: Asia/Karachi' },
  default_daily_target: { label: 'Default daily target per account', hint: 'The application target, not a provider guarantee.', type: 'number' },
  default_delay_seconds: { label: 'Default delay between emails (seconds)', hint: 'Applied to new sender accounts.', type: 'number' },
  max_attempts: { label: 'Maximum attempts per email', hint: 'Temporary errors are retried up to this many tries, then marked failed (applies to new campaigns).', type: 'number' },
  retry_base_seconds: { label: 'Retry back-off start (seconds)', hint: 'Waits double after every failed attempt: 60 s, 120 s, 240 s…', type: 'number' },
  retry_max_seconds: { label: 'Retry back-off maximum (seconds)', hint: 'The wait never grows beyond this.', type: 'number' },
}

function GeneralSettings() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch(() => api.get<{ settings: Record<string, string> }>('/settings'), [])
  const [form, setForm] = useState<Record<string, string>>({})
  const [errs, setErrs] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (data) setForm(data.settings) }, [data])

  async function save(e: FormEvent) {
    e.preventDefault(); setErrs(null); setBusy(true)
    try { await api.put('/settings', { settings: form }); toast.success('Settings saved.'); await reload() }
    catch (err) { setErrs(err instanceof ApiError ? err.message : 'Could not save') }
    finally { setBusy(false) }
  }

  return (
    <Card className="p-5">
      <h2 className="mb-1 text-base font-semibold">Sending defaults</h2>
      {error && <ErrorBanner message={error} onRetry={reload} />}
      {loading && !data ? <PageLoader /> : (
        <form onSubmit={save} className="space-y-4">
          {errs && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{errs}</div>}
          <div className="grid gap-4 md:grid-cols-2">
            {Object.entries(LABELS).map(([k, m]) => <TextInput key={k} label={m.label} hint={m.hint} type={m.type ?? 'text'} value={form[k] ?? ''} onChange={(e) => setForm((f) => ({ ...f, [k]: e.target.value }))} />)}
          </div>
          <TextArea label="Footer added to every email" rows={3} value={form.email_footer ?? ''} onChange={(e) => setForm((f) => ({ ...f, email_footer: e.target.value }))}
            hint="Typically your business name and postal address. An unsubscribe link is always included as well." />
          <Button type="submit" loading={busy}>Save settings</Button>
        </form>
      )}
    </Card>
  )
}

function Suppression() {
  const toast = useToast()
  const [q, setQ] = useState('')
  const [reason, setReason] = useState('')
  const [page, setPage] = useState(1)
  const dq = useDebounced(q)
  const { data, loading, error, reload } = useFetch(() => api.get<Page<SuppressionEntry>>('/suppression', { q: dq, reason, page, page_size: 25 }), [dq, reason, page])
  const [text, setText] = useState('')
  const [addReason, setAddReason] = useState('manual')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [removing, setRemoving] = useState<SuppressionEntry | null>(null)

  async function add(e: FormEvent) {
    e.preventDefault(); setBusy(true)
    try {
      const r = await api.post<{ added: number; already_present: number; invalid: number }>('/suppression', { text, reason: addReason, note: note || null })
      toast.success(`${r.added} added, ${r.already_present} already on the list${r.invalid ? `, ${r.invalid} invalid ignored` : ''}.`)
      setText(''); setNote(''); await reload()
    } catch (err) { toast.error(err instanceof ApiError ? err.message : 'Could not add') }
    finally { setBusy(false) }
  }
  async function remove() {
    if (!removing) return
    try { await api.del(`/suppression/${removing.id}`); toast.success('Removed from the suppression list.'); setRemoving(null); await reload() }
    catch (err) { toast.error(err instanceof ApiError ? err.message : 'Could not remove'); setRemoving(null) }
  }

  return (
    <Card className="p-5">
      <h2 className="mb-1 text-base font-semibold">Suppression list (do not contact)</h2>
      <p className="mb-4 text-sm text-slate-500">Addresses here are never emailed, in any campaign. People who click “unsubscribe” and addresses that permanently bounce are added automatically.</p>
      <form onSubmit={add} className="mb-5 grid gap-3 md:grid-cols-3">
        <div className="md:col-span-2"><TextArea label="Add addresses" rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="One per line, or comma-separated" /></div>
        <div className="space-y-3">
          <SelectInput label="Reason" value={addReason} onChange={(e) => setAddReason(e.target.value)}>
            {['manual', 'unsubscribed', 'complaint', 'invalid', 'hard_bounce'].map((r) => <option key={r} value={r}>{humanise(r)}</option>)}
          </SelectInput>
          <TextInput label="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
        <div><Button type="submit" loading={busy} disabled={!text.trim()}>Add to suppression list</Button></div>
      </form>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <SearchBox value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="Search addresses" />
        <div className="w-44"><SelectInput label="" aria-label="Reason" value={reason} onChange={(e) => { setReason(e.target.value); setPage(1) }}><option value="">All reasons</option>{['manual', 'unsubscribed', 'complaint', 'invalid', 'hard_bounce'].map((r) => <option key={r} value={r}>{humanise(r)}</option>)}</SelectInput></div>
      </div>
      {error && <ErrorBanner message={error} onRetry={reload} />}
      <TableCard>
        {loading && !data ? <PageLoader /> : !data?.items.length ? <EmptyState title="The suppression list is empty" /> : (
          <>
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50"><tr>{['Address', 'Reason', 'Note', 'Added', ''].map((h, i) => <th key={i} className="th">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-slate-100">{data.items.map((s) => (
                <tr key={s.id}><td className="td font-medium text-slate-900">{s.email}</td><td className="td"><Badge tone={s.reason === 'unsubscribed' ? 'blue' : s.reason === 'hard_bounce' ? 'red' : 'slate'}>{humanise(s.reason)}</Badge></td>
                  <td className="td text-xs">{s.note ?? '—'}</td><td className="td whitespace-nowrap text-xs">{formatDateTime(s.created_at)}</td>
                  <td className="td"><Button size="sm" variant="ghost" className="text-red-600" onClick={() => setRemoving(s)}>Remove</Button></td></tr>
              ))}</tbody>
            </table>
            <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </TableCard>
      <ConfirmDialog open={!!removing} danger title="Remove from suppression list?" confirmLabel="Remove" onConfirm={remove} onCancel={() => setRemoving(null)}
        message={<>Removing <strong>{removing?.email}</strong> makes it possible to email this address again. Only do this if the person has asked to be contacted again.</>} />
    </Card>
  )
}

function ChangePassword() {
  const toast = useToast()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent) {
    e.preventDefault(); setErr(null)
    if (next.length < 10) return setErr('The new password must be at least 10 characters.')
    setBusy(true)
    try { await api.post('/auth/change-password', { current_password: current, new_password: next }); toast.success('Password changed.'); setCurrent(''); setNext('') }
    catch (e2) { setErr(e2 instanceof ApiError ? e2.message : 'Could not change password') }
    finally { setBusy(false) }
  }
  return (
    <Card className="p-5">
      <h2 className="mb-3 text-base font-semibold">Change your password</h2>
      <form onSubmit={submit} className="grid max-w-xl gap-3 sm:grid-cols-2">
        {err && <div className="sm:col-span-2"><Notice tone="red">{err}</Notice></div>}
        <TextInput label="Current password" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
        <TextInput label="New password" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} hint="At least 10 characters." />
        <div><Button type="submit" loading={busy} disabled={!current || !next}>Change password</Button></div>
      </form>
    </Card>
  )
}

function AuditLog() {
  const [open, setOpen] = useState(false)
  const [page, setPage] = useState(1)
  const { data, loading, error } = useFetch(() => (open ? api.get<Page<AuditEntry>>('/audit-logs', { page, page_size: 25 }) : Promise.resolve(null)), [open, page])
  return (
    <Card className="p-5">
      <div className="flex items-center justify-between"><h2 className="text-base font-semibold">Audit log</h2><Button size="sm" variant="secondary" onClick={() => setOpen(!open)}>{open ? 'Hide' : 'Show'}</Button></div>
      {open && (
        <div className="mt-3">
          {error && <ErrorBanner message={error} />}
          {loading && !data ? <PageLoader /> : data && (
            <TableCard>
              <table className="min-w-full divide-y divide-slate-200"><thead className="bg-slate-50"><tr>{['Time', 'User', 'Action', 'Item', 'Details'].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
                <tbody className="divide-y divide-slate-100">{data.items.map((a) => (
                  <tr key={a.id}><td className="td whitespace-nowrap text-xs">{formatDateTime(a.created_at)}</td><td className="td text-xs">{a.user_email ?? '—'}</td><td className="td">{humanise(a.action)}</td>
                    <td className="td text-xs">{a.entity_type ? `${a.entity_type} ${a.entity_id ?? ''}` : '—'}</td><td className="td max-w-xs truncate text-xs" title={a.detail ? JSON.stringify(a.detail) : ''}>{a.detail ? JSON.stringify(a.detail) : ''}</td></tr>
                ))}</tbody></table>
              <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
            </TableCard>
          )}
        </div>
      )}
    </Card>
  )
}
