import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Card, EmptyState, ErrorBanner, PageHeader, PageLoader, Pagination, ProgressBar, SearchBox, SelectInput, StatCard, StatusBadge, TableCard } from '../components/ui'
import { useDebounced, useFetch } from '../hooks/useFetch'
import { ACCOUNT_STATUS_LABEL, CAMPAIGN_STATUS_LABEL, formatNumber } from '../lib/format'
import { api } from '../services/api'
import type { Account, Campaign, Overview, Page } from '../types'

export function Dashboard() {
  const [q, setQ] = useState('')
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const dq = useDebounced(q)
  const overview = useFetch(() => api.get<Overview>('/dashboard/overview'), [], 10000)
  const accounts = useFetch(() => api.get<Account[]>('/dashboard/accounts'), [], 10000)
  const campaigns = useFetch(() => api.get<Page<Campaign>>('/dashboard/campaigns', { q: dq, status, page, page_size: 8 }), [dq, status, page], 10000)

  const o = overview.data
  return (
    <>
      <PageHeader title="Dashboard" subtitle="Live figures from your database. “Sent” means the SMTP server accepted the message; it does not guarantee inbox delivery." />
      {overview.error && <ErrorBanner message={overview.error} onRetry={overview.reload} />}
      {overview.loading && !o ? <PageLoader /> : o && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <StatCard label="Total campaigns" value={formatNumber(o.total_campaigns)} hint={`${o.running_campaigns} running`} />
          <StatCard label="Total recipients" value={formatNumber(o.total_recipients)} hint="across all campaigns" />
          <StatCard label="Emails sent" value={formatNumber(o.emails_sent)} hint="accepted by SMTP server" tone="green" />
          <StatCard label="Pending emails" value={formatNumber(o.emails_pending)} hint="queued or waiting for capacity" />
          <StatCard label="Failed emails" value={formatNumber(o.emails_failed)} tone={o.emails_failed ? 'red' : undefined} />
          <StatCard label="Skipped" value={formatNumber(o.emails_skipped)} hint="suppressed addresses" />
          <StatCard label="Connected accounts" value={formatNumber(o.connected_accounts)} hint={`of ${o.total_accounts} accounts`} />
          <StatCard label="Disabled accounts" value={formatNumber(o.disabled_accounts)} />
        </div>
      )}

      <h2 className="mb-3 mt-8 text-lg font-semibold">Sender accounts</h2>
      {accounts.error && <ErrorBanner message={accounts.error} onRetry={accounts.reload} />}
      <TableCard>
        {accounts.loading && !accounts.data ? <PageLoader /> : !accounts.data?.length ? (
          <EmptyState title="No sender accounts yet" text="Connect a mailbox to start sending." action={<Link className="text-sm font-medium text-brand-600 underline" to="/accounts">Add a sender account</Link>} />
        ) : (
          <table className="min-w-full divide-y divide-slate-200">
            <thead className="bg-slate-50"><tr>{['Sender email', 'Daily limit', 'Sent today', 'Remaining', 'Failed', 'Connection'].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-slate-100">
              {accounts.data.map((a) => (
                <tr key={a.id}>
                  <td className="td font-medium text-slate-900">{a.email}</td>
                  <td className="td tabular-nums">{formatNumber(a.effective_daily_cap)}{!a.limit_verified && <span className="ml-2 text-xs text-amber-700">limit unverified</span>}</td>
                  <td className="td tabular-nums">{formatNumber(a.sent_today)}</td>
                  <td className="td tabular-nums">{formatNumber(a.remaining_today)}</td>
                  <td className="td tabular-nums">{formatNumber(a.failed_total)}</td>
                  <td className="td"><StatusBadge status={a.status} label={ACCOUNT_STATUS_LABEL[a.status]} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </TableCard>

      <div className="mb-3 mt-8 flex flex-wrap items-end justify-between gap-3">
        <h2 className="text-lg font-semibold">Campaigns</h2>
        <div className="flex flex-wrap items-end gap-2">
          <SearchBox value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="Search campaigns" />
          <div className="w-40"><SelectInput label="" aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}>
            <option value="">All statuses</option>
            {Object.entries(CAMPAIGN_STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </SelectInput></div>
        </div>
      </div>
      {campaigns.error && <ErrorBanner message={campaigns.error} onRetry={campaigns.reload} />}
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          {campaigns.loading && !campaigns.data ? <PageLoader /> : !campaigns.data?.items.length ? (
            <EmptyState title="No campaigns found" text={q || status ? 'Try a different search or filter.' : 'Create your first campaign from the Campaigns page.'} />
          ) : (
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50"><tr>{['Campaign', 'Recipients', 'Sent', 'Pending', 'Failed', 'Status', 'Progress'].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-slate-100">
                {campaigns.data.items.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50">
                    <td className="td font-medium"><Link className="text-brand-700 hover:underline" to={`/campaigns/${c.id}`}>{c.name}</Link></td>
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
        {campaigns.data && <Pagination page={page} pageSize={campaigns.data.page_size} total={campaigns.data.total} onPage={setPage} />}
      </Card>
    </>
  )
}
