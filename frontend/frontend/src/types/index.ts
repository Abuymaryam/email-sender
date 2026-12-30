export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export type AccountStatus = 'connected' | 'disconnected' | 'authentication_failed' | 'connection_error' | 'disabled'

export interface User { id: number; email: string; role: string }

export interface Account {
  id: number
  name: string | null
  email: string
  smtp_host: string
  smtp_port: number
  encryption: 'ssl' | 'starttls' | 'none'
  username: string
  password_set: boolean
  status: AccountStatus
  is_enabled: boolean
  last_connected_at: string | null
  last_error: string | null
  daily_target: number
  provider_daily_limit: number | null
  limit_verified: boolean
  hourly_limit: number | null
  per_minute_limit: number | null
  delay_seconds: number
  timezone: string
  effective_daily_cap: number
  sent_today: number
  remaining_today: number
  failed_total: number
  created_at: string
}

export interface ActionResult { ok: boolean; message: string; account: Account | null }

export interface Template {
  id: number
  name: string
  subject: string
  body: string
  body_format: 'text' | 'html'
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface TemplatePreview { subject: string; body: string; body_format: 'text' | 'html' }

export interface InvalidRecord { value: string; line: number; reason: string }
export interface DuplicateRecord { email: string; line: number }
export interface SheetInfo { name: string; columns: string[] }

export interface Validation {
  total_rows: number
  valid_count: number
  invalid_count: number
  duplicate_count: number
  suppressed_count: number
  valid_preview: string[]
  invalid: InvalidRecord[]
  duplicates: DuplicateRecord[]
  truncated: boolean
  file_type: string | null
  sheets: SheetInfo[] | null
  selected_sheet: string | null
  selected_column: number | null
  columns: string[] | null
  has_header: boolean | null
}

export interface RecipientList {
  id: number
  name: string
  source: string
  recipient_count: number
  consent_note: string | null
  created_at: string
}

export interface ImportResult { list: RecipientList; validation: Validation }
export interface RecipientRow { id: number; email: string; created_at: string }

export type CampaignStatus = 'draft' | 'running' | 'paused' | 'completed' | 'cancelled'

export interface Campaign {
  id: number
  name: string
  status: CampaignStatus
  recipient_list_name: string | null
  created_at: string
  started_at: string | null
  completed_at: string | null
  total: number
  sent: number
  pending: number
  failed: number
  skipped: number
  cancelled: number
  progress: number
  sender_account_ids: number[]
}

export interface CampaignPreview {
  campaign_id: number
  name: string
  status: CampaignStatus
  recipient_list: string | null
  totals: { total: number; sent: number; pending: number; failed: number; skipped: number; cancelled: number; progress: number }
  template_distribution: { template_id: number | null; name: string; count: number; percent: number }[]
  senders: { id: number; email: string; eligible: boolean; daily_cap: number; remaining_today: number; provider_daily_limit: number | null }[]
  estimated_days: number | null
  warnings: string[]
  samples: { to: string; template_name: string; subject: string; body: string; body_format: 'text' | 'html' }[]
  can_start: boolean
}

export type JobStatus = 'pending' | 'queued' | 'sending' | 'sent' | 'failed' | 'skipped' | 'cancelled'

export interface Job {
  id: number
  recipient_email: string
  status: JobStatus
  attempts: number
  sender_email: string | null
  template_name: string | null
  sent_at: string | null
  last_error: string | null
  unconfirmed: boolean
  smtp_code: number | null
  created_at: string
}

export interface LogEntry {
  id: number
  created_at: string
  campaign_id: number | null
  campaign_name: string | null
  sender_email: string | null
  recipient_email: string
  template_name: string | null
  status: string
  status_label: string
  attempt_no: number
  smtp_code: number | null
  smtp_response: string | null
  error_message: string | null
}

export interface Overview {
  total_campaigns: number
  running_campaigns: number
  total_recipients: number
  recipients_in_lists: number
  recipient_lists: number
  emails_sent: number
  emails_pending: number
  emails_failed: number
  emails_skipped: number
  connected_accounts: number
  disabled_accounts: number
  total_accounts: number
}

export interface SuppressionEntry { id: number; email: string; reason: string; note: string | null; created_at: string }
export interface AuditEntry { id: number; created_at: string; user_email: string | null; action: string; entity_type: string | null; entity_id: string | null; detail: Record<string, unknown> | null }
