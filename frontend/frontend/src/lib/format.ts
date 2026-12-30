export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString(undefined, { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}

export const formatNumber = (n: number | null | undefined): string => (n === null || n === undefined ? '—' : n.toLocaleString())

export function humanise(s: string): string {
  const t = s.replace(/_/g, ' ')
  return t.charAt(0).toUpperCase() + t.slice(1)
}

export const ACCOUNT_STATUS_LABEL: Record<string, string> = {
  connected: 'Connected',
  disconnected: 'Disconnected',
  authentication_failed: 'Authentication failed',
  connection_error: 'Connection error',
  disabled: 'Disabled',
}

export const JOB_STATUS_LABEL: Record<string, string> = {
  pending: 'Pending',
  queued: 'Queued',
  sending: 'Sending',
  sent: 'Sent / Accepted by SMTP server',
  failed: 'Failed',
  skipped: 'Skipped',
  cancelled: 'Cancelled',
  retry: 'Retry scheduled',
  test: 'Test email accepted',
}

export const CAMPAIGN_STATUS_LABEL: Record<string, string> = {
  draft: 'Draft', running: 'Running', paused: 'Paused', completed: 'Completed', cancelled: 'Cancelled',
}

export type Tone = 'green' | 'red' | 'amber' | 'blue' | 'slate' | 'violet'

export function statusTone(status: string): Tone {
  switch (status) {
    case 'connected': case 'sent': case 'completed': case 'test': return 'green'
    case 'authentication_failed': case 'connection_error': case 'failed': return 'red'
    case 'paused': case 'retry': case 'pending': case 'disconnected': return 'amber'
    case 'running': case 'queued': case 'sending': return 'blue'
    default: return 'slate'
  }
}

export function fileToLabel(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

/** Mirrors the backend: the mailbox username defaults to the full email address. */
export function guessSmtpDefaults(): { smtp_host: string; smtp_port: number; encryption: 'ssl' } {
  return { smtp_host: 'smtp.hostinger.com', smtp_port: 465, encryption: 'ssl' }
}
