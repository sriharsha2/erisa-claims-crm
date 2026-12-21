import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, money, type ClaimSummary } from '../api'

function statusPillClass(status: string) {
  return `pill pill-${status.replace(/[^A-Za-z]/g, '')}`
}

function deadlineCell(row: ClaimSummary) {
  if (row.days_until_deadline === null) {
    return <span className="deadline none">No deadline on file</span>
  }
  if (row.days_until_deadline < 0) {
    return (
      <span className="deadline overdue">
        {Math.abs(row.days_until_deadline)} days overdue
        <br />
        <span className="small muted">was {row.appeal_deadline}</span>
      </span>
    )
  }
  if (row.days_until_deadline <= 14) {
    return (
      <span className="deadline soon">
        {row.days_until_deadline} days left
        <br />
        <span className="small muted">{row.appeal_deadline}</span>
      </span>
    )
  }
  return (
    <span className="deadline">
      {row.days_until_deadline} days left
      <br />
      <span className="small muted">{row.appeal_deadline}</span>
    </span>
  )
}

export function QueuePage() {
  const [rows, setRows] = useState<ClaimSummary[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')

  useEffect(() => {
    api('/queue')
      .then(setRows)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false))
  }, [])

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return rows.filter((r) => {
      if (status && r.status !== status) return false
      if (!needle) return true
      return (
        r.claim_number.toLowerCase().includes(needle) ||
        r.payer_name.toLowerCase().includes(needle) ||
        r.hospital_name.toLowerCase().includes(needle) ||
        (r.patient_ref ?? '').toLowerCase().includes(needle)
      )
    })
  }, [rows, query, status])

  const overdue = rows.filter((r) => r.deadline_passed).length
  const dueSoon = rows.filter(
    (r) => r.days_until_deadline !== null && r.days_until_deadline >= 0 && r.days_until_deadline <= 14,
  ).length

  return (
    <div>
      <h1>Work queue</h1>
      <p className="lede">
        The claims to work today, in the right order: appeal deadline first, then the
        money still owed. {rows.length} open claims
        {overdue > 0 && (
          <>
            {' — '}
            <strong style={{ color: 'var(--danger)' }}>
              {overdue} appeal deadline{overdue === 1 ? '' : 's'} already passed
            </strong>
          </>
        )}
        {dueSoon > 0 && `, ${dueSoon} due within 14 days`}.
      </p>

      {error && <div className="notice error">{error}</div>}

      <div className="toolbar">
        <input
          type="search"
          placeholder="Search claim, payer, hospital, patient…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          style={{ minWidth: 280 }}
        />
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          <option>New</option>
          <option>In Review</option>
          <option>Appealed</option>
        </select>
        <span className="spacer" />
        <span className="muted small">
          Total still owed on this list: {money(filtered.reduce((s, r) => s + r.amount_owed, 0))}
        </span>
      </div>

      {loading ? (
        <p className="muted">Loading the queue…</p>
      ) : filtered.length === 0 ? (
        <div className="card">
          <p>No claims match. The queue is clear — or try a different search.</p>
        </div>
      ) : (
        <div className="card" style={{ padding: 0, overflowX: 'auto' }}>
          <table>
            <thead>
              <tr>
                <th>Claim</th>
                <th>Hospital</th>
                <th>Payer</th>
                <th>Denial reason</th>
                <th>Appeal deadline</th>
                <th className="num">Still owed</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((row) => (
                <tr key={row.id}>
                  <td>
                    <Link to={`/claims/${row.id}`}>{row.claim_number}</Link>
                    <br />
                    <span className="small muted">{row.patient_ref ?? ''}</span>
                  </td>
                  <td>{row.hospital_name}</td>
                  <td>{row.payer_name}</td>
                  <td>{row.denial_reason ?? '—'}</td>
                  <td>{deadlineCell(row)}</td>
                  <td className="num">
                    {money(row.amount_owed)}
                    {row.paid_total > 0 && (
                      <span className="small muted">
                        <br />
                        {money(row.paid_total)} received
                      </span>
                    )}
                  </td>
                  <td>
                    <span className={statusPillClass(row.status)}>{row.status}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
