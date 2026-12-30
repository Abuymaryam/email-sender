import { useState } from 'react'
import type { FormEvent } from 'react'
import { Badge, Button, Checkbox, ConfirmDialog, EmptyState, ErrorBanner, Modal, Notice, PageHeader, PageLoader, SelectInput, StatusBadge, TableCard, TextInput } from '../components/ui'
import { useToast } from '../components/Toast'
import { useFetch } from '../hooks/useFetch'
import { ACCOUNT_STATUS_LABEL, formatDateTime, formatNumber } from '../lib/format'
import { api, ApiError } from '../services/api'
import type { Account, ActionResult } from '../types'

interface FormState {
  name: string; email: string; smtp_host: string; smtp_port: string; encryption: 'ssl' | 'starttls' | 'none'; username: string; password: string
  daily_target: string; provider_daily_limit: string; limit_verified: boolean; hourly_limit: string; per_minute_limit: string; delay_seconds: string; timezone: string
}

const EMPTY: FormState = {
  name: '', email: '', smtp_host: 'smtp.hostinger.com', smtp_port: '465', encryption: 'ssl', username: '', password: '',
  daily_target: '500', provider_daily_limit: '', limit_verified: false, hourly_limit: '', per_minute_limit: '', delay_seconds: '3', timezone: 'UTC',
}

const PRESETS = [
  { label: 'Hostinger Email · SSL 465', host: 'smtp.hostinger.com', port: '465', enc: 'ssl' as const },
  { label: 'Hostinger Email · STARTTLS 587', host: 'smtp.hostinger.com', port: '587', enc: 'starttls' as const },
  { label: 'Titan Email · SSL 465', host: 'smtp.titan.email', port: '465', enc: 'ssl' as const },
]

const TIMEZONES = ['UTC', 'Asia/Karachi', 'Asia/Dubai', 'Asia/Kolkata', 'Europe/London', 'Europe/Berlin', 'America/New_York', 'America/Chicago', 'America/Los_Angeles', 'Australia/Sydney']

function fromAccount(a: Account): FormState {
  return {
    name: a.name ?? '', email: a.email, smtp_host: a.smtp_host, smtp_port: String(a.smtp_port), encryption: a.encryption, username: a.username, password: '',
    daily_target: String(a.daily_target), provider_daily_limit: a.provider_daily_limit?.toString() ?? '', limit_verified: a.limit_verified,
    hourly_limit: a.hourly_limit?.toString() ?? '', per_minute_limit: a.per_minute_limit?.toString() ?? '', delay_seconds: String(a.delay_seconds), timezone: a.timezone,
  }
}

const num = (s: string): number | null => (s.trim() === '' ? null : Number(s))

export function SenderAccounts() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch(() => api.get<Account[]>('/sender-accounts'), [], 15000)
  const [editing, setEditing] = useState<Account | 'new' | null>(null)
  const [testing, setTesting] = useState<Account | null>(null)
  const [deleting, setDeleting] = useState<Account | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  async function act(a: Account, key: string, path: string, body?: unknown) {
    setBusy(`${a.id}:${key}`)
    try {
      const r = await api.post<ActionResult>(`/sender-accounts/${a.id}/${path}`, body)
      r.ok ? toast.success(r.message) : toast.error(r.message)
      await reload()
    } catch (e) { toast.error(e instanceof ApiError ? e.message : 'Action failed') }
    finally { setBusy(null) }
  }

  async function remove() {
    if (!deleting) return
    setBusy(`${deleting.id}:delete`)
    try { await api.del(`/sender-accounts/${deleting.id}`); toast.success('Account deleted.'); setDeleting(null); await reload() }
    catch (e) { toast.error(e instanceof ApiError ? e.message : 'Could not delete'); setDeleting(null) }
    finally { setBusy(null) }
  }

  return (
    <>
      <PageHeader title="Sender Accounts" subtitle="Connect the mailboxes that send your emails. Each account is verified with a real SMTP login before it can be used."
        actions={<Button onClick={() => setEditing('new')}>Add sender account</Button>} />
      {error && <ErrorBanner message={error} onRetry={reload} />}
      <div className="mb-4"><Notice tone="amber"><strong>500 per day is only the application’s target.</strong> Hostinger’s real allowance depends on your plan and can change. Enter your plan’s limit and mark it verified — accounts with an unverified limit can send test emails but cannot be used in campaigns.</Notice></div>
      <TableCard>
        {loading && !data ? <PageLoader /> : !data?.length ? (
          <EmptyState title="No sender accounts yet" text="Add your first Hostinger mailbox. The password is encrypted on the server and never shown again." action={<Button onClick={() => setEditing('new')}>Add sender account</Button>} />
        ) : (
          <table className="min-w-full divide-y divide-slate-200">
            <thead className="bg-slate-50"><tr>{['Sender', 'Status', 'Daily target', 'Provider limit', 'Sent today', 'Remaining', 'Failed', 'Last connected', ''].map((h, i) => <th key={i} className="th">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-slate-100">
              {data.map((a) => (
                <tr key={a.id} className="align-top">
                  <td className="td"><div className="font-medium text-slate-900">{a.email}</div><div className="text-xs text-slate-500">{a.name || '—'} · {a.smtp_host}:{a.smtp_port} {a.encryption.toUpperCase()}</div></td>
                  <td className="td">
                    <StatusBadge status={a.status} label={ACCOUNT_STATUS_LABEL[a.status]} />
                    {a.last_error && a.status !== 'connected' && <p className="mt-1 max-w-xs text-xs text-red-600">{a.last_error}</p>}
                  </td>
                  <td className="td tabular-nums">{formatNumber(a.daily_target)}</td>
                  <td className="td tabular-nums">
                    {a.provider_daily_limit ? formatNumber(a.provider_daily_limit) : '—'}
                    <div className="mt-0.5">{a.limit_verified ? <Badge tone="green">verified</Badge> : <Badge tone="amber">unverified</Badge>}</div>
                    {(a.hourly_limit || a.per_minute_limit) && <div className="mt-0.5 text-xs text-slate-500">{a.hourly_limit ? `${a.hourly_limit}/h ` : ''}{a.per_minute_limit ? `${a.per_minute_limit}/min` : ''}</div>}
                  </td>
                  <td className="td tabular-nums">{formatNumber(a.sent_today)}</td>
                  <td className="td tabular-nums">{formatNumber(a.remaining_today)}</td>
                  <td className="td tabular-nums">{formatNumber(a.failed_total)}</td>
                  <td className="td whitespace-nowrap text-xs">{formatDateTime(a.last_connected_at)}</td>
                  <td className="td">
                    <div className="flex min-w-[15rem] flex-wrap gap-1.5">
                      <Button size="sm" variant="secondary" loading={busy === `${a.id}:test`} onClick={() => act(a, 'test', 'test-connection')}>Test connection</Button>
                      <Button size="sm" variant="secondary" onClick={() => setTesting(a)}>Send test email</Button>
                      <Button size="sm" variant="secondary" onClick={() => setEditing(a)}>Edit</Button>
                      {a.is_enabled
                        ? <Button size="sm" variant="ghost" loading={busy === `${a.id}:dis`} onClick={() => act(a, 'dis', 'disable')}>Disable</Button>
                        : <Button size="sm" variant="ghost" loading={busy === `${a.id}:en`} onClick={() => act(a, 'en', 'enable')}>Enable</Button>}
                      {a.status === 'connected' && <Button size="sm" variant="ghost" loading={busy === `${a.id}:disc`} onClick={() => act(a, 'disc', 'disconnect')}>Disconnect</Button>}
                      <Button size="sm" variant="ghost" className="text-red-600" onClick={() => setDeleting(a)}>Delete</Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </TableCard>

      {editing && <AccountForm account={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onSaved={async (r) => { setEditing(null); r.ok ? toast.success(r.message) : toast.error(r.message); await reload() }} />}
      {testing && <TestEmailDialog account={testing} onClose={() => setTesting(null)} onDone={reload} />}
      <ConfirmDialog open={!!deleting} danger title="Delete sender account?" confirmLabel="Delete" loading={!!deleting && busy === `${deleting.id}:delete`}
        message={<>This permanently removes <strong>{deleting?.email}</strong> and its stored credentials. Existing email logs are kept.</>} onConfirm={remove} onCancel={() => setDeleting(null)} />
    </>
  )
}

function AccountForm({ account, onClose, onSaved }: { account: Account | null; onClose: () => void; onSaved: (r: ActionResult) => void }) {
  const [f, setF] = useState<FormState>(account ? fromAccount(account) : EMPTY)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const set = <K extends keyof FormState>(k: K, v: FormState[K]) => setF((s) => ({ ...s, [k]: v }))

  async function submit(e: FormEvent) {
    e.preventDefault()
    setErrors({}); setFormError(null)
    const local: Record<string, string> = {}
    if (!f.email.includes('@')) local.email = 'Enter the sender email address'
    if (!account && !f.password) local.password = 'Enter the mailbox password'
    if (f.limit_verified && !f.provider_daily_limit) local.provider_daily_limit = 'Enter the provider’s daily limit before marking it verified'
    if (Object.keys(local).length) { setErrors(local); return }

    const body: Record<string, unknown> = {
      name: f.name.trim() || null, email: f.email.trim(), smtp_host: f.smtp_host.trim(), smtp_port: Number(f.smtp_port), encryption: f.encryption,
      username: f.username.trim() || f.email.trim(), daily_target: Number(f.daily_target), provider_daily_limit: num(f.provider_daily_limit),
      limit_verified: f.limit_verified, hourly_limit: num(f.hourly_limit), per_minute_limit: num(f.per_minute_limit), delay_seconds: Number(f.delay_seconds), timezone: f.timezone.trim(),
    }
    if (f.password) body.password = f.password
    if (account) { body.clear_hourly_limit = f.hourly_limit.trim() === ''; body.clear_per_minute_limit = f.per_minute_limit.trim() === '' }
    setBusy(true)
    try {
      const r = account ? await api.patch<ActionResult>(`/sender-accounts/${account.id}`, body) : await api.post<ActionResult>('/sender-accounts', body)
      onSaved(r)
    } catch (err) {
      if (err instanceof ApiError) { setErrors(err.fields); setFormError(err.message) } else setFormError('Could not save the account')
    } finally { setBusy(false) }
  }

  return (
    <Modal open wide title={account ? 'Edit sender account' : 'Add sender account'} onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button><Button type="submit" form="account-form" loading={busy}>{account ? 'Save changes' : 'Save and verify connection'}</Button></>}>
      <form id="account-form" onSubmit={submit} className="space-y-5" noValidate>
        {formError && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{formError}</div>}
        <div>
          <p className="label">Quick settings</p>
          <div className="flex flex-wrap gap-2">{PRESETS.map((p) => (
            <button type="button" key={p.label} className="rounded-full border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
              onClick={() => setF((s) => ({ ...s, smtp_host: p.host, smtp_port: p.port, encryption: p.enc }))}>{p.label}</button>
          ))}</div>
          <p className="mt-1 text-xs text-slate-500">These only prefill the fields. Titan Email and Google Workspace mailboxes use different servers — check your mailbox settings in hPanel.</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextInput label="Sender name (optional)" value={f.name} onChange={(e) => set('name', e.target.value)} error={errors.name} />
          <TextInput label="Sender email address" type="email" value={f.email} onChange={(e) => set('email', e.target.value)} error={errors.email} required />
          <TextInput label="SMTP host" value={f.smtp_host} onChange={(e) => set('smtp_host', e.target.value)} error={errors.smtp_host} />
          <div className="grid grid-cols-2 gap-3">
            <TextInput label="SMTP port" type="number" value={f.smtp_port} onChange={(e) => set('smtp_port', e.target.value)} error={errors.smtp_port} />
            <SelectInput label="Encryption" value={f.encryption} onChange={(e) => set('encryption', e.target.value as FormState['encryption'])}>
              <option value="ssl">SSL (465)</option><option value="starttls">STARTTLS (587)</option><option value="none">None (testing only)</option>
            </SelectInput>
          </div>
          <TextInput label="SMTP username" placeholder={f.email || 'Full email address'} value={f.username} onChange={(e) => set('username', e.target.value)} hint="Hostinger Email: the full email address." error={errors.username} />
          <TextInput label="SMTP password" type="password" autoComplete="new-password" value={f.password} onChange={(e) => set('password', e.target.value)} error={errors.password}
            placeholder={account ? 'Leave empty to keep the saved password' : ''} hint="Encrypted on the server. It is never shown again." />
        </div>
        <fieldset className="space-y-4 rounded-lg border border-slate-200 p-4">
          <legend className="px-1 text-sm font-semibold text-slate-700">Sending limits</legend>
          <div className="grid gap-4 sm:grid-cols-3">
            <TextInput label="Daily target (app)" type="number" min={1} value={f.daily_target} onChange={(e) => set('daily_target', e.target.value)} error={errors.daily_target} hint="Your own goal. Default 500." />
            <TextInput label="Provider daily limit" type="number" min={1} value={f.provider_daily_limit} onChange={(e) => set('provider_daily_limit', e.target.value)} error={errors.provider_daily_limit} hint="Per mailbox, from your plan." />
            <TextInput label="Delay between emails (s)" type="number" min={0} step="0.5" value={f.delay_seconds} onChange={(e) => set('delay_seconds', e.target.value)} error={errors.delay_seconds} />
            <TextInput label="Hourly limit (optional)" type="number" min={1} value={f.hourly_limit} onChange={(e) => set('hourly_limit', e.target.value)} error={errors.hourly_limit} />
            <TextInput label="Per-minute limit (optional)" type="number" min={1} value={f.per_minute_limit} onChange={(e) => set('per_minute_limit', e.target.value)} error={errors.per_minute_limit} />
            <div>
              <TextInput label="Daily reset timezone" list="tz-list" value={f.timezone} onChange={(e) => set('timezone', e.target.value)} error={errors.timezone} />
              <datalist id="tz-list">{TIMEZONES.map((t) => <option key={t} value={t} />)}</datalist>
            </div>
          </div>
          <Checkbox checked={f.limit_verified} onChange={(v) => set('limit_verified', v)} label="I have verified this provider limit"
            hint="Without verification this account cannot be used in campaigns. The application always uses the lowest of target, provider, hourly and per-minute limits." />
        </fieldset>
      </form>
    </Modal>
  )
}

function TestEmailDialog({ account, onClose, onDone }: { account: Account; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const [to, setTo] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<ActionResult | null>(null)
  async function send(e: FormEvent) {
    e.preventDefault()
    setBusy(true); setResult(null)
    try { const r = await api.post<ActionResult>(`/sender-accounts/${account.id}/send-test`, { to_email: to.trim() }); setResult(r); onDone() }
    catch (err) { toast.error(err instanceof ApiError ? err.message : 'Could not send') }
    finally { setBusy(false) }
  }
  return (
    <Modal open title={`Send test email from ${account.email}`} onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Close</Button><Button type="submit" form="test-form" loading={busy}>Send test email</Button></>}>
      <form id="test-form" onSubmit={send} className="space-y-3">
        <TextInput label="Send to" type="email" required value={to} onChange={(e) => setTo(e.target.value)} placeholder="you@example.com" hint="Use an address you control. A test email counts toward this account’s daily allowance." />
        {result && <Notice tone={result.ok ? 'green' : 'red'}>{result.message}</Notice>}
      </form>
    </Modal>
  )
}
