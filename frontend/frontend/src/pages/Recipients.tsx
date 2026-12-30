import { useRef, useState } from 'react'
import { useToast } from '../components/Toast'
import { Badge, Button, Card, Checkbox, ConfirmDialog, EmptyState, ErrorBanner, Modal, Notice, PageHeader, PageLoader, Pagination, SearchBox, SelectInput, TableCard, TextArea, TextInput } from '../components/ui'
import { useDebounced, useFetch } from '../hooks/useFetch'
import { fileToLabel, formatDateTime, formatNumber } from '../lib/format'
import { api, ApiError } from '../services/api'
import type { ImportResult, Page, RecipientList, RecipientRow, Validation } from '../types'

type Mode = 'paste' | 'file'
type ResultTab = 'valid' | 'invalid' | 'duplicates'

export function Recipients() {
  const toast = useToast()
  const lists = useFetch(() => api.get<RecipientList[]>('/recipients/lists'), [])
  const [mode, setMode] = useState<Mode>('paste')
  const [name, setName] = useState('')
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [sheet, setSheet] = useState<string>('')
  const [column, setColumn] = useState<number | null>(null)
  const [hasHeader, setHasHeader] = useState<boolean | null>(null)
  const [validation, setValidation] = useState<Validation | null>(null)
  const [tab, setTab] = useState<ResultTab>('valid')
  const [consent, setConsent] = useState(false)
  const [consentNote, setConsentNote] = useState('')
  const [busy, setBusy] = useState<'validate' | 'save' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [viewing, setViewing] = useState<RecipientList | null>(null)
  const [deleting, setDeleting] = useState<RecipientList | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  function reset() { setText(''); setFile(null); setSheet(''); setColumn(null); setHasHeader(null); setValidation(null); setName(''); setConsent(false); setConsentNote(''); setError(null); if (fileInput.current) fileInput.current.value = '' }

  function fileForm(f: File, s: string, c: number | null, h: boolean | null): FormData {
    const fd = new FormData()
    fd.append('file', f)
    if (s) fd.append('sheet', s)
    if (c !== null) fd.append('column', String(c))
    if (h !== null) fd.append('has_header', String(h))
    return fd
  }

  async function validateText() {
    setBusy('validate'); setError(null)
    try { setValidation(await api.post<Validation>('/recipients/validate-text', { text })); setTab('valid') }
    catch (e) { setError(e instanceof ApiError ? e.message : 'Validation failed') }
    finally { setBusy(null) }
  }

  async function validateFile(f: File, s = '', c: number | null = null, h: boolean | null = null) {
    setBusy('validate'); setError(null)
    try {
      const v = await api.upload<Validation>('/recipients/validate-file', fileForm(f, s, c, h))
      setValidation(v); setSheet(v.selected_sheet ?? ''); setColumn(v.selected_column); setHasHeader(v.has_header); setTab('valid')
      if (!name) setName(f.name.replace(/\.[^.]+$/, ''))
    } catch (e) { setValidation(null); setError(e instanceof ApiError ? e.message : 'Could not read the file') }
    finally { setBusy(null) }
  }

  async function save() {
    setBusy('save'); setError(null)
    try {
      let r: ImportResult
      if (mode === 'paste') r = await api.post<ImportResult>('/recipients/import-text', { name, text, consent_confirmed: consent, consent_note: consentNote || null })
      else {
        const fd = fileForm(file!, sheet, column, hasHeader)
        fd.append('name', name); fd.append('consent_confirmed', String(consent)); if (consentNote) fd.append('consent_note', consentNote)
        r = await api.upload<ImportResult>('/recipients/import-file', fd)
      }
      toast.success(`Recipient list “${r.list.name}” created with ${formatNumber(r.list.recipient_count)} addresses.`)
      reset(); await lists.reload()
    } catch (e) { setError(e instanceof ApiError ? e.message : 'Could not save the list') }
    finally { setBusy(null) }
  }

  async function removeList() {
    if (!deleting) return
    try { await api.del(`/recipients/lists/${deleting.id}`); toast.success('List deleted.'); setDeleting(null); await lists.reload() }
    catch (e) { toast.error(e instanceof ApiError ? e.message : 'Could not delete'); setDeleting(null) }
  }

  const canSave = !!validation && validation.valid_count > 0 && name.trim().length > 0 && consent && busy === null
  const v = validation

  return (
    <>
      <PageHeader title="Recipients" subtitle="Add the addresses you are authorised to contact. Everything is validated first: invalid and duplicate entries are shown to you, never silently dropped." />
      <Card className="p-5">
        <div className="mb-4 inline-flex rounded-lg bg-slate-100 p-1 text-sm" role="tablist">
          {([['paste', 'Paste addresses'], ['file', 'Upload CSV / Excel']] as const).map(([m, label]) => (
            <button key={m} role="tab" aria-selected={mode === m} onClick={() => { setMode(m); setValidation(null); setError(null) }}
              className={`rounded-md px-4 py-1.5 font-medium ${mode === m ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600'}`}>{label}</button>
          ))}
        </div>

        {error && <ErrorBanner message={error} />}

        {mode === 'paste' ? (
          <div className="space-y-3">
            <TextArea label="Email addresses" rows={7} className="font-mono text-xs" value={text} onChange={(e) => { setText(e.target.value); setValidation(null) }}
              placeholder={'recipient1@example.com\nrecipient2@example.com, recipient3@example.com'} hint="One address per line, or separated by commas." />
            <Button onClick={validateText} loading={busy === 'validate'} disabled={!text.trim()}>Validate addresses</Button>
          </div>
        ) : (
          <div className="space-y-3">
            <div>
              <label className="label" htmlFor="recipient-file">CSV or Excel (.xlsx) file</label>
              <input id="recipient-file" ref={fileInput} type="file" accept=".csv,.xlsx" className="block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-brand-50 file:px-4 file:py-2 file:text-sm file:font-medium file:text-brand-700"
                onChange={(e) => { const f = e.target.files?.[0] ?? null; setFile(f); setValidation(null); if (f) void validateFile(f) }} />
              <p className="mt-1 text-xs text-slate-500">Maximum 5 MB. {file && `Selected: ${file.name} (${fileToLabel(file.size)})`}</p>
            </div>
            {v?.sheets && file && (
              <div className="grid gap-3 sm:grid-cols-3">
                {v.sheets.length > 1 && (
                  <SelectInput label="Worksheet" value={sheet} onChange={(e) => { setSheet(e.target.value); void validateFile(file, e.target.value, null, hasHeader) }}>
                    {v.sheets.map((s) => <option key={s.name} value={s.name}>{s.name}</option>)}
                  </SelectInput>
                )}
                <SelectInput label="Email column" value={column ?? 0} onChange={(e) => { const c = Number(e.target.value); setColumn(c); void validateFile(file, sheet, c, hasHeader) }}>
                  {(v.columns ?? []).map((c, i) => <option key={i} value={i}>{c || `Column ${i + 1}`}</option>)}
                </SelectInput>
                <div className="flex items-end pb-2"><Checkbox checked={!!hasHeader} onChange={(h) => { setHasHeader(h); void validateFile(file, sheet, column, h) }} label="First row is a header" /></div>
              </div>
            )}
            {busy === 'validate' && <div className="text-sm text-slate-500">Reading file…</div>}
          </div>
        )}

        {v && (
          <div className="mt-6 space-y-4 border-t border-slate-200 pt-5">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              {[['Rows read', v.total_rows, ''], ['Valid (unique)', v.valid_count, 'text-green-700'], ['Invalid', v.invalid_count, v.invalid_count ? 'text-red-600' : ''], ['Duplicates removed', v.duplicate_count, v.duplicate_count ? 'text-amber-700' : ''], ['Already suppressed', v.suppressed_count, v.suppressed_count ? 'text-amber-700' : '']].map(([l, n, c]) => (
                <div key={l as string} className="rounded-lg border border-slate-200 p-3"><p className="text-xs text-slate-500">{l}</p><p className={`text-xl font-semibold tabular-nums ${c}`}>{formatNumber(n as number)}</p></div>
              ))}
            </div>
            {v.suppressed_count > 0 && <Notice tone="amber">{v.suppressed_count} valid address(es) are on the suppression list. They stay in the list but will be skipped automatically when sending.</Notice>}
            <div>
              <div className="mb-2 flex gap-1 border-b border-slate-200 text-sm" role="tablist">
                {([['valid', `Valid (${v.valid_count})`], ['invalid', `Invalid (${v.invalid_count})`], ['duplicates', `Duplicates (${v.duplicate_count})`]] as const).map(([k, l]) => (
                  <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`-mb-px border-b-2 px-3 py-2 font-medium ${tab === k ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-500'}`}>{l}</button>
                ))}
              </div>
              <div className="max-h-64 overflow-auto rounded-lg border border-slate-200">
                {tab === 'valid' && (v.valid_preview.length ? <ul className="divide-y divide-slate-100 text-sm">{v.valid_preview.map((e) => <li key={e} className="px-3 py-1.5">{e}</li>)}{v.valid_count > v.valid_preview.length && <li className="px-3 py-1.5 text-xs text-slate-500">…and {formatNumber(v.valid_count - v.valid_preview.length)} more</li>}</ul> : <p className="p-4 text-sm text-slate-500">No valid addresses found.</p>)}
                {tab === 'invalid' && (v.invalid.length ? <table className="min-w-full text-sm"><thead className="bg-slate-50"><tr><th className="th">Line</th><th className="th">Value</th><th className="th">Problem</th></tr></thead><tbody className="divide-y divide-slate-100">{v.invalid.map((i, k) => <tr key={k}><td className="td tabular-nums">{i.line}</td><td className="td break-all font-mono text-xs">{i.value}</td><td className="td text-red-600">{i.reason}</td></tr>)}</tbody></table> : <p className="p-4 text-sm text-slate-500">No invalid records.</p>)}
                {tab === 'duplicates' && (v.duplicates.length ? <table className="min-w-full text-sm"><thead className="bg-slate-50"><tr><th className="th">Line</th><th className="th">Address (already listed above)</th></tr></thead><tbody className="divide-y divide-slate-100">{v.duplicates.map((d, k) => <tr key={k}><td className="td tabular-nums">{d.line}</td><td className="td">{d.email}</td></tr>)}</tbody></table> : <p className="p-4 text-sm text-slate-500">No duplicates.</p>)}
              </div>
              {v.truncated && <p className="mt-1 text-xs text-slate-500">Only the first 2,000 invalid / duplicate records are shown.</p>}
            </div>

            <div className="space-y-3 rounded-lg bg-slate-50 p-4">
              <TextInput label="List name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. March customers" />
              <TextArea label="Consent / lawful basis (recommended)" rows={2} value={consentNote} onChange={(e) => setConsentNote(e.target.value)} placeholder="e.g. Customers who opted in on the website checkout, Jan–Mar 2026" hint="Saved with the list for your records." />
              <Checkbox checked={consent} onChange={setConsent} label={<strong>I confirm that I am authorised to contact every address in this list.</strong>} hint="Uploading an address does not by itself give permission to email it. You are responsible for having consent or another lawful basis." />
              <Button onClick={save} disabled={!canSave} loading={busy === 'save'}>Create list with {formatNumber(v.valid_count)} addresses</Button>
            </div>
          </div>
        )}
      </Card>

      <h2 className="mb-3 mt-8 text-lg font-semibold">Recipient lists</h2>
      {lists.error && <ErrorBanner message={lists.error} onRetry={lists.reload} />}
      <TableCard>
        {lists.loading && !lists.data ? <PageLoader /> : !lists.data?.length ? <EmptyState title="No recipient lists yet" text="Validate some addresses above and create your first list." /> : (
          <table className="min-w-full divide-y divide-slate-200">
            <thead className="bg-slate-50"><tr>{['List', 'Source', 'Addresses', 'Consent note', 'Created', ''].map((h, i) => <th key={i} className="th">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-slate-100">
              {lists.data.map((l) => (
                <tr key={l.id}>
                  <td className="td font-medium text-slate-900">{l.name}</td>
                  <td className="td"><Badge>{l.source.toUpperCase()}</Badge></td>
                  <td className="td tabular-nums">{formatNumber(l.recipient_count)}</td>
                  <td className="td max-w-xs truncate text-xs" title={l.consent_note ?? ''}>{l.consent_note || '—'}</td>
                  <td className="td whitespace-nowrap text-xs">{formatDateTime(l.created_at)}</td>
                  <td className="td"><div className="flex gap-1.5"><Button size="sm" variant="secondary" onClick={() => setViewing(l)}>View</Button><Button size="sm" variant="ghost" className="text-red-600" onClick={() => setDeleting(l)}>Delete</Button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </TableCard>
      {viewing && <ListViewer list={viewing} onClose={() => setViewing(null)} />}
      <ConfirmDialog open={!!deleting} danger title="Delete recipient list?" confirmLabel="Delete" onConfirm={removeList} onCancel={() => setDeleting(null)}
        message={<>Delete <strong>{deleting?.name}</strong>? Campaigns already created from it keep their own copy of the recipients.</>} />
    </>
  )
}

function ListViewer({ list, onClose }: { list: RecipientList; onClose: () => void }) {
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const dq = useDebounced(q)
  const { data, loading, error } = useFetch(() => api.get<Page<RecipientRow>>(`/recipients/lists/${list.id}/recipients`, { q: dq, page, page_size: 50 }), [dq, page])
  return (
    <Modal open wide title={`${list.name} (${formatNumber(list.recipient_count)})`} onClose={onClose} footer={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      <div className="mb-3"><SearchBox value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="Search addresses" /></div>
      {error && <ErrorBanner message={error} />}
      {loading && !data ? <PageLoader /> : (
        <div className="rounded-lg border border-slate-200">
          <ul className="max-h-80 divide-y divide-slate-100 overflow-auto text-sm">{data?.items.map((r) => <li key={r.id} className="px-3 py-1.5">{r.email}</li>)}{!data?.items.length && <li className="p-4 text-slate-500">No matching addresses.</li>}</ul>
          {data && <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />}
        </div>
      )}
    </Modal>
  )
}
