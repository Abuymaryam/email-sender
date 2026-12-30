import { useState } from 'react'
import { Card, EmptyState, ErrorBanner, PageHeader, PageLoader, Pagination, SearchBox, SelectInput, StatusBadge } from '../components/ui'
import { useDebounced, useFetch } from '../hooks/useFetch'
import { JOB_STATUS_LABEL, formatDateTime } from '../lib/format'
import { api } from '../services/api'
import type { Account, Campaign, LogEntry, Page } from '../types'

export function Logs() {
  const [status, setStatus] = useState('')
  const [campaignId, setCampaignId] = useState('')
  const [senderId, setSenderId] = useState('')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const dq = useDebounced(q)
  const campaigns = useFetch(() => api.get<Page<Campaign>>('/campaigns', { page_size: 200 }), [])
  const accounts = useFetch(() => api.get<Account[]>('/sender-accounts'), [])
  const logs = useFetch(() => api.get<Page<LogEntry>>('/logs', { status, campaign_id: campaignId, sender_account_id: senderId, q: dq, page, page_size: 50 }), [status, campaignId, senderId, dq, page], 10000)
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(1) }

  return (
    <>
      <PageHeader title="Email Logs" subtitle="One row for every send attempt. “Sent / Accepted by SMTP server” means the mail server took the message — it is not a delivery or inbox confirmation." />
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <SearchBox value={q} onChange={reset(setQ)} placeholder="Search recipient" />
        <div className="w-52"><SelectInput label="" aria-label="Status" value={status} onChange={(e) => reset(setStatus)(e.target.value)}>
          <option value="">All statuses</option>{['sent', 'failed', 'retry', 'skipped', 'cancelled', 'test'].map((s) => <option key={s} value={s}>{JOB_STATUS_LABEL[s]}</option>)}</SelectInput></div>
        <div className="w-52"><SelectInput label="" aria-label="Campaign" value={campaignId} onChange={(e) => reset(setCampaignId)(e.target.value)}>
          <option value="">All campaigns</option>{campaigns.data?.items.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</SelectInput></div>
        <div className="w-52"><SelectInput label="" aria-label="Sender" value={senderId} onChange={(e) => reset(setSenderId)(e.target.value)}>
          <option value="">All senders</option>{accounts.data?.map((a) => <option key={a.id} value={a.id}>{a.email}</option>)}</SelectInput></div>
      </div>
      {logs.error && <ErrorBanner message={logs.error} onRetry={logs.reload} />}
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          {logs.loading && !logs.data ? <PageLoader /> : !logs.data?.items.length ? <EmptyState title="No log entries" text="Entries appear here as soon as emails are processed." /> : (
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50"><tr>{['Time', 'Recipient', 'Campaign', 'Sender', 'Template', 'Status', 'Try', 'SMTP response / error'].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-slate-100">
                {logs.data.items.map((l) => (
                  <tr key={l.id} className="align-top">
                    <td className="td whitespace-nowrap text-xs">{formatDateTime(l.created_at)}</td>
                    <td className="td font-medium text-slate-900">{l.recipient_email}</td>
                    <td className="td">{l.campaign_name ?? '—'}</td>
                    <td className="td text-xs">{l.sender_email ?? '—'}</td>
                    <td className="td">{l.template_name ?? '—'}</td>
                    <td className="td"><StatusBadge status={l.status} label={l.status_label} /></td>
                    <td className="td tabular-nums">{l.attempt_no || '—'}</td>
                    <td className="td max-w-sm text-xs text-slate-600">{l.error_message ?? ''}{l.smtp_code ? <span className="block text-slate-400">SMTP {l.smtp_code} {l.smtp_response ?? ''}</span> : null}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        {logs.data && <Pagination page={page} pageSize={logs.data.page_size} total={logs.data.total} onPage={setPage} />}
      </Card>
    </>
  )
}
