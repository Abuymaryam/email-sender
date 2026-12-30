import { useState } from 'react'
import type { FormEvent } from 'react'
import { BodyPreview } from '../components/IframePreview'
import { useToast } from '../components/Toast'
import { Badge, Button, Card, Checkbox, ConfirmDialog, EmptyState, ErrorBanner, Modal, Notice, PageHeader, PageLoader, TextArea, TextInput } from '../components/ui'
import { useFetch } from '../hooks/useFetch'
import { formatDateTime } from '../lib/format'
import { api, ApiError } from '../services/api'
import type { Template, TemplatePreview } from '../types'

const MAX = 10

export function Templates() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch(() => api.get<Template[]>('/templates'), [])
  const [editing, setEditing] = useState<Template | 'new' | null>(null)
  const [previewing, setPreviewing] = useState<Template | null>(null)
  const [deleting, setDeleting] = useState<Template | null>(null)
  const [busy, setBusy] = useState(false)
  const count = data?.length ?? 0
  const activeCount = data?.filter((t) => t.is_active).length ?? 0

  async function toggle(t: Template) {
    try { await api.patch(`/templates/${t.id}`, { is_active: !t.is_active }); await reload() }
    catch (e) { toast.error(e instanceof ApiError ? e.message : 'Could not update') }
  }
  async function remove() {
    if (!deleting) return
    setBusy(true)
    try { await api.del(`/templates/${deleting.id}`); toast.success('Template deleted.'); setDeleting(null); await reload() }
    catch (e) { toast.error(e instanceof ApiError ? e.message : 'Could not delete') }
    finally { setBusy(false) }
  }

  return (
    <>
      <PageHeader title="Email Templates" subtitle={`You write the templates; nothing is generated for you. Each recipient is randomly assigned one ACTIVE template when a campaign is created. (${count} of ${MAX} used)`}
        actions={<Button disabled={count >= MAX} onClick={() => setEditing('new')} title={count >= MAX ? 'Maximum of 10 templates reached' : undefined}>Add template</Button>} />
      {error && <ErrorBanner message={error} onRetry={reload} />}
      {data && count > 0 && activeCount === 0 && <div className="mb-4"><Notice tone="amber">No template is active. Campaigns cannot be created or started until at least one template is active.</Notice></div>}
      {loading && !data ? <PageLoader /> : !data?.length ? (
        <Card><EmptyState title="No templates yet" text="Write your first email template. You can use {{email}} and {{unsubscribe_url}} in the subject or body." action={<Button onClick={() => setEditing('new')}>Add template</Button>} /></Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {data.map((t) => (
            <Card key={t.id} className="flex flex-col p-4">
              <div className="flex items-start justify-between gap-2">
                <h3 className="font-semibold text-slate-900">{t.name}</h3>
                <Badge tone={t.is_active ? 'green' : 'slate'}>{t.is_active ? 'Active' : 'Inactive'}</Badge>
              </div>
              <p className="mt-1 truncate text-sm text-slate-600" title={t.subject}>{t.subject}</p>
              <p className="mt-2 line-clamp-3 flex-1 whitespace-pre-line text-xs text-slate-500">{t.body_format === 'html' ? t.body.replace(/<[^>]+>/g, ' ') : t.body}</p>
              <p className="mt-3 text-xs text-slate-400">{t.body_format.toUpperCase()} · created {formatDateTime(t.created_at)} · updated {formatDateTime(t.updated_at)}</p>
              <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-100 pt-3">
                <Button size="sm" variant="secondary" onClick={() => setPreviewing(t)}>Preview</Button>
                <Button size="sm" variant="secondary" onClick={() => setEditing(t)}>Edit</Button>
                <Button size="sm" variant="ghost" onClick={() => toggle(t)}>{t.is_active ? 'Deactivate' : 'Activate'}</Button>
                <Button size="sm" variant="ghost" className="text-red-600" onClick={() => setDeleting(t)}>Delete</Button>
              </div>
            </Card>
          ))}
        </div>
      )}
      {editing && <TemplateForm template={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onSaved={async () => { setEditing(null); toast.success('Template saved.'); await reload() }} />}
      {previewing && <TemplatePreviewModal template={previewing} onClose={() => setPreviewing(null)} />}
      <ConfirmDialog open={!!deleting} danger title="Delete template?" confirmLabel="Delete" loading={busy} onConfirm={remove} onCancel={() => setDeleting(null)}
        message={<>Delete <strong>{deleting?.name}</strong>? Campaigns that were already created keep their own saved copy of this template.</>} />
    </>
  )
}

function TemplateForm({ template, onClose, onSaved }: { template: Template | null; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(template?.name ?? '')
  const [subject, setSubject] = useState(template?.subject ?? '')
  const [body, setBody] = useState(template?.body ?? '')
  const [format, setFormat] = useState<'text' | 'html'>(template?.body_format ?? 'text')
  const [active, setActive] = useState(template?.is_active ?? true)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [preview, setPreview] = useState<TemplatePreview | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setErrors({}); setFormError(null)
    const local: Record<string, string> = {}
    if (!name.trim()) local.name = 'Give the template a name'
    if (!subject.trim()) local.subject = 'Enter the email subject'
    if (!body.trim()) local.body = 'Enter the email body'
    if (Object.keys(local).length) { setErrors(local); return }
    setBusy(true)
    try {
      const payload = { name, subject, body, body_format: format, is_active: active }
      if (template) await api.patch(`/templates/${template.id}`, payload); else await api.post('/templates', payload)
      onSaved()
    } catch (err) { if (err instanceof ApiError) { setErrors(err.fields); setFormError(err.message) } else setFormError('Could not save') }
    finally { setBusy(false) }
  }
  async function doPreview() {
    try { setPreview(await api.post<TemplatePreview>('/templates/preview', { subject, body, body_format: format })) }
    catch (e) { setFormError(e instanceof ApiError ? e.message : 'Preview failed') }
  }

  return (
    <Modal open wide title={template ? 'Edit template' : 'New template'} onClose={onClose}
      footer={<><Button variant="secondary" onClick={doPreview} type="button">Preview</Button><Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button><Button type="submit" form="tpl-form" loading={busy}>Save template</Button></>}>
      <form id="tpl-form" onSubmit={submit} className="space-y-4" noValidate>
        {formError && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{formError}</div>}
        <TextInput label="Template name" value={name} onChange={(e) => setName(e.target.value)} error={errors.name} />
        <TextInput label="Email subject" value={subject} onChange={(e) => setSubject(e.target.value)} error={errors.subject} />
        <div>
          <span className="label">Body format</span>
          <div className="flex gap-4 text-sm">
            {(['text', 'html'] as const).map((f) => (
              <label key={f} className="flex items-center gap-2"><input type="radio" name="fmt" checked={format === f} onChange={() => setFormat(f)} /> {f === 'text' ? 'Plain text' : 'HTML'}</label>
            ))}
          </div>
        </div>
        <TextArea label="Email body" rows={10} className="font-mono text-xs" value={body} onChange={(e) => setBody(e.target.value)} error={errors.body}
          hint="Available placeholders: {{email}} (the recipient) and {{unsubscribe_url}}. If you do not add {{unsubscribe_url}}, an unsubscribe link is appended automatically." />
        <Checkbox checked={active} onChange={setActive} label="Active" hint="Only active templates are assigned to new campaigns." />
        {preview && (
          <div><p className="label">Preview (sample recipient)</p><p className="mb-2 text-sm"><strong>Subject:</strong> {preview.subject}</p><BodyPreview body={preview.body} format={preview.body_format} /></div>
        )}
      </form>
    </Modal>
  )
}

function TemplatePreviewModal({ template, onClose }: { template: Template; onClose: () => void }) {
  const { data, loading, error } = useFetch(() => api.post<TemplatePreview>(`/templates/${template.id}/preview`), [template.id])
  return (
    <Modal open wide title={`Preview: ${template.name}`} onClose={onClose} footer={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      {loading ? <PageLoader /> : error ? <ErrorBanner message={error} /> : data && (
        <div className="space-y-3"><p className="text-sm"><strong>Subject:</strong> {data.subject}</p><BodyPreview body={data.body} format={data.body_format} />
          <p className="text-xs text-slate-500">Shown with the sample address recipient@example.com.</p></div>
      )}
    </Modal>
  )
}
