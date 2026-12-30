import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { BodyPreview } from '../components/IframePreview'
import { useToast } from '../components/Toast'
import { Badge, Button, Card, ConfirmDialog, EmptyState, ErrorBanner, Modal, Notice, PageHeader, PageLoader, Pagination, ProgressBar, SearchBox, SelectInput, StatCard, StatusBadge } from '../components/ui'
import { useDebounced, useFetch } from '../hooks/useFetch'
import { CAMPAIGN_STATUS_LABEL, JOB_STATUS_LABEL, formatDateTime, formatNumber } from '../lib/format'
import { api, ApiError } from '../services/api'
import type { Campaign, CampaignPreview, Job, Page } from '../types'

type Action = 'start' | 'pause' | 'resume' | 'cancel' | 'delete' | null

export function CampaignDetail() {
  const { id } = useParams()
  const nav = useNavigate()
  const toast = useToast()
  const cid = Number(id)
  const camp = useFetch(() => api.get<Campaign>(`/campaigns/${cid}`), [cid], 4000)
  const c = camp.data
  const preview = useFetch(() => api.get<CampaignPreview>(`/campaigns/${cid}/preview`), [cid, c?.status === 'draft'], c?.status === 'draft' ? 15000 : undefined)
  const [confirming, setConfirming] = useState<Action>(null)
  const [busy, setBusy] = useState(false)
  const [sample, setSample] = useState(0)

  async function run(action: Exclude<Action, null>) {
    setBusy(true)
    try {
      if (action === 'delete') { await api.del(`/campaigns/${cid}`); toast.success('Campaign deleted.'); nav('/campaigns'); return }
      await api.post<Campaign>(`/campaigns/${cid}/${action}`, action === 'start' ? { confirm: true } : undefined)
      toast.success({ start: 'Campaign started. Emails will be sent in the background.', pause: 'Campaign paused.', resume: 'Campaign resumed.', cancel: 'Campaign cancelled.' }[action])
      setConfirming(null)
      await Promise.all([camp.reload(), preview.reload()])
    } catch (e) { toast.error(e instanceof ApiError ? e.message : 'Action failed'); setConfirming(null) }
    finally { setBusy(false) }
  }

  if (camp.loading && !c) return <PageLoader />
  if (camp.error && !c) return <ErrorBanner message={camp.error} onRetry={camp.reload} />
  if (!c) return null
  const p = preview.data

  return (
    <>
      <div className="mb-2 text-sm"><Link to="/campaigns" className="text-slate-500 hover:text-brand-600">← Campaigns</Link></div>
      <PageHeader title={c.name} subtitle={`Recipient list: ${c.recipient_list_name ?? '(deleted)'} · created ${formatDateTime(c.created_at)}`}
        actions={<>
          <StatusBadge status={c.status} label={CAMPAIGN_STATUS_LABEL[c.status]} />
          {c.status === 'draft' && <Button onClick={() => setConfirming('start')} disabled={!p?.can_start}>Review &amp; start</Button>}
          {c.status === 'running' && <Button variant="secondary" onClick={() => setConfirming('pause')}>Pause</Button>}
          {c.status === 'paused' && <Button onClick={() => run('resume')} loading={busy}>Resume</Button>}
          {['draft', 'running', 'paused'].includes(c.status) && <Button variant="secondary" className="text-red-600" onClick={() => setConfirming('cancel')}>Cancel campaign</Button>}
          {['draft', 'completed', 'cancelled'].includes(c.status) && <Button variant="ghost" className="text-red-600" onClick={() => setConfirming('delete')}>Delete</Button>}
        </>} />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <StatCard label="Total recipients" value={formatNumber(c.total)} />
        <StatCard label="Sent" value={formatNumber(c.sent)} hint="accepted by SMTP server" tone="green" />
        <StatCard label="Pending" value={formatNumber(c.pending)} />
        <StatCard label="Failed" value={formatNumber(c.failed)} tone={c.failed ? 'red' : undefined} />
        <StatCard label="Skipped" value={formatNumber(c.skipped)} hint="suppressed" />
      </div>
      <div className="mt-4"><ProgressBar value={c.progress} /></div>
      {c.status === 'running' && c.pending > 0 && <p className="mt-2 text-xs text-slate-500">Sending runs in the background; this page refreshes automatically. Emails wait whenever an account reaches its daily, hourly or per-minute limit.</p>}

      {c.status === 'draft' && (
        <div className="mt-6 space-y-4">
          <h2 className="text-lg font-semibold">Campaign summary</h2>
          {preview.error && <ErrorBanner message={preview.error} onRetry={preview.reload} />}
          {preview.loading && !p ? <PageLoader /> : p && (
            <>
              {p.warnings.map((w, i) => <Notice key={i} tone="amber">{w}</Notice>)}
              <div className="grid gap-4 lg:grid-cols-2">
                <Card className="p-4">
                  <h3 className="mb-2 text-sm font-semibold">Random template assignment</h3>
                  <table className="min-w-full text-sm"><thead><tr><th className="th px-0">Template</th><th className="th">Recipients</th><th className="th">Share</th></tr></thead>
                    <tbody>{p.template_distribution.map((t) => <tr key={t.name} className="border-t border-slate-100"><td className="py-2 pr-2">{t.name}</td><td className="td tabular-nums">{formatNumber(t.count)}</td><td className="td tabular-nums">{t.percent}%</td></tr>)}</tbody></table>
                  <p className="mt-2 text-xs text-slate-500">Assigned at random and saved per recipient. Random does not guarantee an equal split.</p>
                </Card>
                <Card className="p-4">
                  <h3 className="mb-2 text-sm font-semibold">Sender accounts</h3>
                  <table className="min-w-full text-sm"><thead><tr><th className="th px-0">Account</th><th className="th">Per day</th><th className="th">Left today</th></tr></thead>
                    <tbody>{p.senders.map((s) => <tr key={s.id} className="border-t border-slate-100"><td className="py-2 pr-2">{s.email} {!s.eligible && <Badge tone="red">can’t send</Badge>}</td><td className="td tabular-nums">{formatNumber(s.daily_cap)}</td><td className="td tabular-nums">{formatNumber(s.remaining_today)}</td></tr>)}</tbody></table>
                  <p className="mt-2 text-xs text-slate-500">{p.estimated_days ? `Estimated duration: about ${p.estimated_days} day${p.estimated_days > 1 ? 's' : ''} at these limits.` : ''}</p>
                </Card>
              </div>
              {!!p.samples.length && (
                <Card className="p-4">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold">Exactly what recipients will receive</h3>
                    <div className="flex gap-1">{p.samples.map((s, i) => <Button key={i} size="sm" variant={i === sample ? 'primary' : 'secondary'} onClick={() => setSample(i)}>{s.to}</Button>)}</div></div>
                  <p className="text-sm"><strong>Template:</strong> {p.samples[sample].template_name}</p>
                  <p className="mb-2 text-sm"><strong>Subject:</strong> {p.samples[sample].subject}</p>
                  <BodyPreview body={p.samples[sample].body} format={p.samples[sample].body_format} />
                </Card>
              )}
            </>
          )}
        </div>
      )}

      {c.status !== 'draft' && <JobsTable campaignId={cid} onChanged={camp.reload} />}

      <Modal open={confirming === 'start'} wide title="Start this campaign?" onClose={() => setConfirming(null)}
        footer={<><Button variant="secondary" onClick={() => setConfirming(null)} disabled={busy}>Go back</Button><Button onClick={() => run('start')} loading={busy}>Yes, start sending</Button></>}>
        {p && (
          <div className="space-y-3 text-sm">
            <p>You are about to send <strong>{formatNumber(p.totals.pending)} emails</strong> from <strong>{p.senders.filter((s) => s.eligible).length} sender account(s)</strong> using <strong>{p.template_distribution.length} template(s)</strong>.</p>
            {p.totals.skipped > 0 && <p>{formatNumber(p.totals.skipped)} suppressed address(es) will be skipped.</p>}
            {p.warnings.map((w, i) => <Notice key={i} tone="amber">{w}</Notice>)}
            <Notice tone="blue">Every email includes an unsubscribe link. You can pause or cancel at any time; emails already accepted by the SMTP server cannot be recalled. By starting you confirm you are authorised to contact all recipients.</Notice>
          </div>
        )}
      </Modal>
      <ConfirmDialog open={confirming === 'pause'} title="Pause campaign?" message="Sending stops as soon as possible. Emails already being sent finish, the rest wait until you resume." confirmLabel="Pause" loading={busy} onConfirm={() => run('pause')} onCancel={() => setConfirming(null)} />
      <ConfirmDialog open={confirming === 'cancel'} danger title="Cancel campaign?" message="All emails that have not been sent yet are cancelled and cannot be resumed. Emails already sent stay sent." confirmLabel="Cancel campaign" loading={busy} onConfirm={() => run('cancel')} onCancel={() => setConfirming(null)} />
      <ConfirmDialog open={confirming === 'delete'} danger title="Delete campaign?" message="The campaign and its email records are permanently removed. The email log history is kept." confirmLabel="Delete" loading={busy} onConfirm={() => run('delete')} onCancel={() => setConfirming(null)} />
    </>
  )
}

function JobsTable({ campaignId, onChanged }: { campaignId: number; onChanged: () => void }) {
  const toast = useToast()
  const [status, setStatus] = useState('')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [retrying, setRetrying] = useState<Job | null>(null)
  const dq = useDebounced(q)
  const { data, loading, error, reload } = useFetch(() => api.get<Page<Job>>(`/campaigns/${campaignId}/jobs`, { status, q: dq, page, page_size: 25 }), [campaignId, status, dq, page], 6000)

  async function retry() {
    if (!retrying) return
    try { await api.post(`/campaigns/${campaignId}/jobs/${retrying.id}/retry`); toast.success('The email was put back in the queue.'); setRetrying(null); await reload(); onChanged() }
    catch (e) { toast.error(e instanceof ApiError ? e.message : 'Could not retry'); setRetrying(null) }
  }

  return (
    <>
      <div className="mb-3 mt-8 flex flex-wrap items-end justify-between gap-3">
        <h2 className="text-lg font-semibold">Emails</h2>
        <div className="flex flex-wrap items-end gap-2">
          <SearchBox value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="Search recipient" />
          <div className="w-48"><SelectInput label="" aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}>
            <option value="">All statuses</option>{['pending', 'queued', 'sending', 'sent', 'failed', 'skipped', 'cancelled'].map((s) => <option key={s} value={s}>{JOB_STATUS_LABEL[s]}</option>)}
          </SelectInput></div>
        </div>
      </div>
      {error && <ErrorBanner message={error} onRetry={reload} />}
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          {loading && !data ? <PageLoader /> : !data?.items.length ? <EmptyState title="No emails match" /> : (
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50"><tr>{['Recipient', 'Status', 'Template', 'Sender', 'Attempts', 'Sent at', 'Details', ''].map((h, i) => <th key={i} className="th">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((j) => (
                  <tr key={j.id}>
                    <td className="td font-medium text-slate-900">{j.recipient_email}</td>
                    <td className="td"><StatusBadge status={j.status} label={JOB_STATUS_LABEL[j.status]} />{j.unconfirmed && <div className="mt-1"><Badge tone="amber">unconfirmed</Badge></div>}</td>
                    <td className="td">{j.template_name ?? '—'}</td>
                    <td className="td text-xs">{j.sender_email ?? '—'}</td>
                    <td className="td tabular-nums">{j.attempts}</td>
                    <td className="td whitespace-nowrap text-xs">{formatDateTime(j.sent_at)}</td>
                    <td className="td max-w-xs text-xs text-slate-600">{j.last_error ?? (j.smtp_code ? `SMTP ${j.smtp_code}` : '')}</td>
                    <td className="td">{j.status === 'failed' && <Button size="sm" variant="secondary" onClick={() => setRetrying(j)}>Retry…</Button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        {data && <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />}
      </Card>
      <ConfirmDialog open={!!retrying} title="Send this email again?" confirmLabel="Retry once" onConfirm={retry} onCancel={() => setRetrying(null)}
        message={retrying?.unconfirmed
          ? <>This email’s delivery state is <strong>unconfirmed</strong>: the connection dropped while it was being sent, so <strong>{retrying.recipient_email}</strong> may already have received it. Check the sender mailbox’s Sent folder first. Retrying could send a duplicate.</>
          : <>Try sending to <strong>{retrying?.recipient_email}</strong> one more time?</>} />
    </>
  )
}
