import { useState } from 'react'
import { api, ApiError, type ImportReport } from '../api'

function FileRow({
  label,
  hint,
  file,
  onChange,
}: {
  label: string
  hint: string
  file: File | null
  onChange: (f: File | null) => void
}) {
  return (
    <div className="form-row">
      <label>{label}</label>
      <input
        type="file"
        accept=".csv,text/csv"
        onChange={(e) => onChange(e.target.files?.[0] ?? null)}
      />
      <div className="small muted">
        {file ? `Selected: ${file.name}` : hint}
      </div>
    </div>
  )
}

export function ImportPage() {
  const [accounts, setAccounts] = useState<File | null>(null)
  const [claims, setClaims] = useState<File | null>(null)
  const [payments, setPayments] = useState<File | null>(null)
  const [activities, setActivities] = useState<File | null>(null)
  const [report, setReport] = useState<ImportReport | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setError('')
    setReport(null)
    if (!accounts && !claims && !payments && !activities) {
      setError('Choose at least one CSV file to import.')
      return
    }
    const form = new FormData()
    if (accounts) form.append('accounts', accounts)
    if (claims) form.append('claims', claims)
    if (payments) form.append('payments', payments)
    if (activities) form.append('activities', activities)
    setBusy(true)
    try {
      const data = await api('/import', { method: 'POST', body: form })
      setReport(data as ImportReport)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Import failed.')
    } finally {
      setBusy(false)
    }
  }

  const sections: { key: keyof ImportReport; label: string }[] = [
    { key: 'accounts', label: 'Hospitals (accounts)' },
    { key: 'claims', label: 'Claims' },
    { key: 'payments', label: 'Payments' },
    { key: 'activities', label: 'Activities' },
  ]

  return (
    <div>
      <h1>Import files</h1>
      <p className="lede">
        Upload the CSV files a hospital sends. They use the same format as the sample
        data — accounts, claims, payments, activities. You can upload one file or all
        four; re-importing a file is safe, and the report below tells you exactly what
        happened to every row.
      </p>

      {error && <div className="notice error">{error}</div>}

      <div className="card">
        <form onSubmit={submit}>
          <FileRow
            label="accounts.csv — the hospitals"
            hint="Columns: account_id, hospital_name, city, state"
            file={accounts}
            onChange={setAccounts}
          />
          <FileRow
            label="claims.csv — denied claims"
            hint="Columns: account_id, claim_number, patient_ref, payer_name, date_of_service, billed_amount, expected_amount, denial_date, denial_received_date, denial_reason, status, next_follow_up, created_at"
            file={claims}
            onChange={setClaims}
          />
          <FileRow
            label="payments.csv — money from payers"
            hint="Columns: account_id, claim_number, payment_date, amount, reference"
            file={payments}
            onChange={setPayments}
          />
          <FileRow
            label="activities.csv — calls and notes"
            hint="Columns: account_id, claim_number, activity_date, type, author, note"
            file={activities}
            onChange={setActivities}
          />
          <button className="primary" type="submit" disabled={busy}>
            {busy ? 'Importing…' : 'Import files'}
          </button>
        </form>
      </div>

      {report && (
        <div>
          <h2 style={{ fontSize: 17 }}>Import report</h2>
          {sections.map(({ key, label }) => {
            const r = report[key]
            if (r.rows_read === 0 && r.problems.length === 0) return null
            return (
              <div className="card" key={key}>
                <h3 style={{ marginTop: 0, fontSize: 15 }}>{label}</h3>
                <p>
                  {r.rows_read} rows read · {r.created} created · {r.updated} updated ·{' '}
                  {r.skipped} skipped
                </p>
                {r.problems.length > 0 && (
                  <>
                    <p className="small" style={{ fontWeight: 600 }}>
                      Things to look at ({r.problems.length}):
                    </p>
                    <ul className="small">
                      {r.problems.map((p, i) => (
                        <li key={i}>{p}</li>
                      ))}
                    </ul>
                  </>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
