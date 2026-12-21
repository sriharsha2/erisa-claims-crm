/* Small typed wrapper around fetch. The token lives in localStorage; a
   401 anywhere means "sign in again". */

export interface Analyst {
  id: number
  username: string
  name: string
}

export interface ClaimSummary {
  id: number
  account_id: string
  hospital_name: string
  claim_number: string
  patient_ref: string | null
  payer_name: string
  date_of_service: string | null
  billed_amount: number
  expected_amount: number
  paid_total: number
  amount_owed: number
  denial_date: string | null
  denial_received_date: string | null
  denial_reason: string | null
  status: string
  next_follow_up: string | null
  appeal_deadline: string | null
  days_until_deadline: number | null
  deadline_passed: boolean
}

export interface Payment {
  id: number
  payment_date: string | null
  amount: number
  reference: string
}

export interface ActivityCorrection {
  previous_type: string | null
  previous_note: string | null
  reason: string
  corrected_by: string | null
  corrected_at: string
}

export interface Activity {
  id: number
  activity_date: string | null
  type: string
  author_name: string
  note: string
  is_corrected: boolean
  corrections: ActivityCorrection[]
}

export interface StatusHistoryEntry {
  from_status: string | null
  to_status: string
  reason: string | null
  changed_by: string | null
  changed_at: string
}

export interface ClaimDetail extends ClaimSummary {
  payments: Payment[]
  activities: Activity[]
  status_history: StatusHistoryEntry[]
}

export interface Dashboard {
  as_of: string
  recovered_this_month: number
  recovered_this_month_count: number
  total_still_owed: number
  open_claims: number
  deadlines_within_14_days: number
  deadlines_passed: number
  recovered_over_time: { month: string; total: number }[]
  by_hospital: { hospital: string; total: number; claim_count: number }[]
  by_payer: { payer: string; total: number; claim_count: number }[]
}

export interface ImportFileReport {
  rows_read: number
  created: number
  updated: number
  skipped: number
  problems: string[]
}

export interface ImportReport {
  accounts: ImportFileReport
  claims: ImportFileReport
  payments: ImportFileReport
  activities: ImportFileReport
}

export interface AIStatus {
  configured: boolean
  model: string | null
  base_url: string | null
  reachable: boolean | null
  detail: string
}

const TOKEN_KEY = 'erisa-crm-token'
const ANALYST_KEY = 'erisa-crm-analyst'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function getAnalyst(): Analyst | null {
  const raw = localStorage.getItem(ANALYST_KEY)
  return raw ? (JSON.parse(raw) as Analyst) : null
}

export function signOut() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(ANALYST_KEY)
}

export async function login(username: string, password: string): Promise<Analyst> {
  const data = await api('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
    auth: false,
  })
  localStorage.setItem(TOKEN_KEY, data.access_token)
  localStorage.setItem(ANALYST_KEY, JSON.stringify(data.analyst))
  return data.analyst as Analyst
}

interface ApiOptions {
  method?: string
  body?: string | FormData
  auth?: boolean
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function api(path: string, options: ApiOptions = {}) {
  const headers: Record<string, string> = {}
  if (!(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
  }
  if (options.auth !== false) {
    const token = getToken()
    if (token) headers['Authorization'] = `Bearer ${token}`
  }
  const response = await fetch(`/api${path}`, {
    method: options.method ?? 'GET',
    headers,
    body: options.body,
  })
  if (response.status === 401) {
    signOut()
    window.location.href = '/login'
    throw new ApiError(401, 'Your session has expired. Sign in again.')
  }
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new ApiError(response.status, data.detail || `Request failed (${response.status}).`)
  }
  return data
}

export const money = (n: number) =>
  n.toLocaleString('en-US', { style: 'currency', currency: 'USD' })

export const STATUSES = ['New', 'In Review', 'Appealed', 'Paid', 'Denied - Final']
export const CLOSED_STATUSES = new Set(['Paid', 'Denied - Final'])
