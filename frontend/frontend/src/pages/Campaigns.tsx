import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useToast } from '../components/Toast'
import { Button, Card, Checkbox, EmptyState, ErrorBanner, Modal, Notice, PageHeader, PageLoader, Pagination, ProgressBar, SearchBox, SelectInput, StatusBadge, TextInput } from '../components/ui'
import { useDebounced, useFetch } from '../hooks/useFetch'
import { CAMPAIGN_STATUS_LABEL, formatDateTime, formatNumber } from '../lib/format'
import { api, ApiError } from '../services/api'
import type { Account, Campaign, Page, RecipientList, Template } from '../types'

export function Campaigns() {
  const [q, setQ] = useState('')
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const dq = useDebounced(q)
  const { data, loading, error, reload } = useFetch(() => api.get<Page<Campaign>>('/campaigns', { q: dq, status, page, page_size: 15 }), [dq, status, page], 8000)

  return (
    <>
      <PageHeader title="Campaigns" subtitle="A campaign sends your active templates to one recipient list through the sender accounts you choose. Nothing is sent until you review the summary and confirm."
        actions={<Button onClick={() => setCreating(true)}>New campaign</Button>} />
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <SearchBox value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="Search campaigns" />
        <div className="w-44"><SelectInput label="" aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}>
          <option value="">All statuses</option>{Object.entries(CAMPAIGN_STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </SelectInput></div>
      </div>
      {error && <ErrorBanner message={error} onRetry={reload} />}
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          {loading && !data ? <PageLoader /> : !data?.items.length ? (
            <EmptyState title="No campaigns" text={q || status ? 'Nothing matches your filters.' : 'Create a campaign once you have a connected sender account, an active template and a recipient list.'} action={!q && !status ? <Button onClick={() => setCreating(true)}>New campaign</Button> : undefined} />
          ) : (
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50"><tr>{['Campaign', 'List', 'Created', 'Recipients', 'Sent', 'Pending', 'Failed', 'Status', 'Progress'].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50">
                    <td className="td font-medium"><Link className="text-brand-700 hover:underline" to={`/campaigns/${c.id}`}>{c.name}</Link></td>
                    <td className="td">{c.recipient_list_name ?? '—'}</td>
                    <td className="td whitespace-nowrap text-xs">{formatDateTime(c.created_at)}</td>
                    <td className="td tabular-nums">{formatNumber(c.total)}</td>
                    <td className="td tabular-nums">{formatNumber(c.sent)}</td>
                    <td className="td tabular-nums">{formatNumber(c.pending)}</td>
                    <td className="td tabular-nums">{formatNumber(c.failed)}</td>
                    <td className="td"><StatusBadge status={c.status} label={CAMPAIGN_STATUS_LABEL[c.status]} /></td>
                    <td className="td"><ProgressBar value={c.progress} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        {data && <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />}
      </Card>
      {creating && <CreateCampaign onClose={() => setCreating(false)} />}
    </>
  )
}

function CreateCampaign({ onClose }: { onClose: () => void }) {
  const nav = useNavigate()
  const toast = useToast()
  const lists = useFetch(() => api.get<RecipientList[]>('/recipients/lists'), [])
  const accounts = useFetch(() => api.get<Account[]>('/sender-accounts'), [])
  const templates = useFetch(() => api.get<Template[]>('/templates'), [])
  const [name, setName] = useState('')
  const [listId, setListId] = useState('')
  const [selected, setSelected] = useState<number[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const active = templates.data?.filter((t) => t.is_active) ?? []
  const eligible = (a: Account): string | null => {
    if (!a.is_enabled) return 'disabled'
    if (a.status !== 'connected') return 'not connected'
    if (!a.limit_verified || !a.provider_daily_limit) return 'provider limit not verified'
    return null
  }
  const loading = lists.loading || accounts.loading || templates.loading
  const ready = !loading && active.length > 0 && !!lists.data?.length && !!accounts.data?.some((a) => !eligible(a))

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    if (!name.trim()) return setError('Give the campaign a name.')
    if (!listId) return setError('Choose a recipient list.')
    if (!selected.length) return setError('Choose at least one sender account.')
    setBusy(true)
    try {
      const c = await api.post<Campaign>('/campaigns', { name: name.trim(), recipient_list_id: Number(listId), sender_account_ids: selected })
      toast.success('Campaign created as a draft. Review the summary, then start it.')
      nav(`/campaigns/${c.id}`)
    } catch (err) { setError(err instanceof ApiError ? err.message : 'Could not create the campaign') }
    finally { setBusy(false) }
  }

  return (
    <Modal open wide title="New campaign" onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button><Button type="submit" form="camp-form" loading={busy} disabled={!ready}>Create draft</Button></>}>
      {loading ? <PageLoader /> : (
        <form id="camp-form" onSubmit={submit} className="space-y-4" noValidate>
          {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</div>}
          {!active.length && <Notice tone="amber">You need at least one <Link className="underline" to="/templates">active email template</Link>.</Notice>}
          {!lists.data?.length && <Notice tone="amber">You need a <Link className="underline" to="/recipients">recipient list</Link> first.</Notice>}
          {!!accounts.data && !accounts.data.some((a) => !eligible(a)) && <Notice tone="amber">No sender account can send yet. Connect one and mark its provider limit as verified on the <Link className="underline" to="/accounts">Sender Accounts</Link> page.</Notice>}
          <TextInput label="Campaign name" value={name} onChange={(e) => setName(e.target.value)} />
          <SelectInput label="Recipient list" value={listId} onChange={(e) => setListId(e.target.value)}>
            <option value="">Select a list…</option>
            {lists.data?.map((l) => <option key={l.id} value={l.id}>{l.name} ({formatNumber(l.recipient_count)})</option>)}
          </SelectInput>
          <div>
            <p className="label">Sender accounts</p>
            <div className="space-y-2 rounded-lg border border-slate-200 p-3">
              {accounts.data?.map((a) => {
                const why = eligible(a)
                return <Checkbox key={a.id} disabled={!!why} checked={selected.includes(a.id)} onChange={(c) => setSelected((s) => c ? [...s, a.id] : s.filter((x) => x !== a.id))}
                  label={a.email} hint={why ? `Unavailable: ${why}` : `Up to ${formatNumber(a.effective_daily_cap)} per day · ${formatNumber(a.remaining_today)} left today`} />
              })}
              {!accounts.data?.length && <p className="text-sm text-slate-500">No sender accounts.</p>}
            </div>
          </div>
          <div>
            <p className="label">Templates that will be used ({active.length})</p>
            <div className="flex flex-wrap gap-1.5">{active.map((t) => <span key={t.id} className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-700">{t.name}</span>)}</div>
            <p className="mt-1 text-xs text-slate-500">Each recipient is randomly assigned one of these when the campaign is created. The assignment is saved and never changes on retries.</p>
          </div>
        </form>
      )}
    </Modal>
  )
}
