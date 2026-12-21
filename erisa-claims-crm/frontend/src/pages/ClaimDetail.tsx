import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import {
  ApiError,
  api,
  CLOSED_STATUSES,
  money,
  STATUSES,
  type Activity,
  type ClaimDetail,
} from '../api'
import { BackLink } from '../components/Layout'

function statusPillClass(status: string) {
  return `pill pill-${status.replace(/[^A-Za-z]/g, '')}`
}

/** The AI summary box: shows the summary when there is one, and says plainly
    when the model server is not there — never a silent gap. */
function AISummary({ claimId }: { claimId: number }) {
  const [text, setText] = useState<string | null>(null)
  const [model, setModel] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [checked, setChecked] = useState(false)

  async function generate() {
    setBusy(true)
    setError('')
    try {
      const data = await api(`/ai/claim-summary/${claimId}`, { method: 'POST' })
      setText(data.text)
      setModel(data.model ?? null)
      setChecked(true)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'The summary could not be generated.')
      setChecked(true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card">
      <h2 style={{ marginTop: 0, fontSize: 16 }}>AI summary</h2>
      {!checked && !text && (
        <>
          <p className="muted small">
            A short summary of this claim's history, written by the configured model
            server. It only uses the facts on this page.
          </p>
          <button className="primary" onClick={generate} disabled={busy}>
            {busy ? 'Writing summary…' : 'Write summary'}
          </button>
        </>
      )}
      {text && (
        <>
          <p style={{ whiteSpace: 'pre-wrap' }}>{text}</p>
          <p className="small muted">Written by the AI model{model ? ` (${model})` : ''}.</p>
          <button onClick={generate} disabled={busy}>
            Regenerate
          </button>
        </>
      )}
      {error && (
        <div className="notice warn" style={{ marginBottom: 0 }}>
          <strong>AI summary unavailable.</strong> {error}
        </div>
      )}
    </div>
  )
}

export function ClaimDetailPage() {
  const { id } = useParams()
  const claimId = Number(id)
  const [claim, setClaim] = useState<ClaimDetail | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  // Log-work form
  const [activityType, setActivityType] = useState('Call')
  const [activityNote, setActivityNote] = useState('')
  const [activityBusy, setActivityBusy] = useState(false)
  const [activityError, setActivityError] = useState('')

  // Status form
  const [newStatus, setNewStatus] = useState('')
  const [reopenReason, setReopenReason] = useState('')
  const [statusBusy, setStatusBusy] = useState(false)
  const [statusError, setStatusError] = useState('')

  // Correction form (one open at a time)
  const [correctingId, setCorrectingId] = useState<number | null>(null)
  const [correctNote, setCorrectNote] = useState('')
  const [correctReason, setCorrectReason] = useState('')
  const [correctError, setCorrectError] = useState('')

  function refresh() {
    return api(`/claims/${claimId}`).then(setClaim)
  }

  useEffect(() => {
    refresh()
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [claimId])

  async function logActivity(event: React.FormEvent) {
    event.preventDefault()
    setActivityError('')
    setActivityBusy(true)
    try {
      await api(`/claims/${claimId}/activities`, {
        method: 'POST',
        body: JSON.stringify({ type: activityType, note: activityNote }),
      })
      setActivityNote('')
      await refresh()
    } catch (err) {
      setActivityError(err instanceof ApiError ? err.message : 'Could not save the entry.')
    } finally {
      setActivityBusy(false)
    }
  }

  async function changeStatus(event: React.FormEvent) {
    event.preventDefault()
    setStatusError('')
    setStatusBusy(true)
    try {
      const updated = await api(`/claims/${claimId}/status`, {
        method: 'PATCH',
        body: JSON.stringify({
          status: newStatus,
          reason: reopenReason.trim() || undefined,
        }),
      })
      setClaim(updated)
      setNewStatus('')
      setReopenReason('')
    } catch (err) {
      setStatusError(err instanceof ApiError ? err.message : 'Could not change the status.')
    } finally {
      setStatusBusy(false)
    }
  }

  async function correctActivity(activity: Activity, event: React.FormEvent) {
    event.preventDefault()
    setCorrectError('')
    try {
      await api(`/activities/${activity.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ note: correctNote, reason: correctReason }),
      })
      setCorrectingId(null)
      setCorrectNote('')
      setCorrectReason('')
      await refresh()
    } catch (err) {
      setCorrectError(err instanceof ApiError ? err.message : 'Could not save the correction.')
    }
  }

  if (loading) return <p className="muted">Loading the claim…</p>
  if (error) return <div className="notice error">{error}</div>
  if (!claim) return <div className="notice error">Claim not found.</div>

  const reopening = CLOSED_STATUSES.has(claim.status)
  const deadlineText =
    claim.days_until_deadline === null
      ? 'No appeal deadline on file — the denial-received date is missing.'
      : claim.days_until_deadline < 0
        ? `Appeal deadline passed ${Math.abs(claim.days_until_deadline)} days ago (${claim.appeal_deadline}).`
        : `Appeal deadline ${claim.appeal_deadline} — ${claim.days_until_deadline} days left.`

  return (
    <div>
      <BackLink />
      <h1>
        Claim {claim.claim_number}{' '}
        <span className={statusPillClass(claim.status)}>{claim.status}</span>
      </h1>
      <p className="lede">
        {claim.hospital_name} · {claim.payer_name} · Patient {claim.patient_ref ?? '—'} · Denial:{' '}
        {claim.denial_reason ?? '—'}
      </p>

      <div className="grid4">
        <div className="stat">
          <div className="label">Billed</div>
          <div className="value">{money(claim.billed_amount)}</div>
        </div>
        <div className="stat">
          <div className="label">Expected from payer</div>
          <div className="value">{money(claim.expected_amount)}</div>
        </div>
        <div className="stat">
          <div className="label">Payments received</div>
          <div className="value">{money(claim.paid_total)}</div>
          <div className="sub">
            {claim.payments.length} payment{claim.payments.length === 1 ? '' : 's'} — a claim
            counts as paid when money arrives, not when someone says it will.
          </div>
        </div>
        <div className={`stat ${claim.amount_owed > 0 ? 'danger' : ''}`}>
          <div className="label">Still owed</div>
          <div className="value">{money(claim.amount_owed)}</div>
        </div>
      </div>

      <div className={`notice ${claim.deadline_passed ? 'error' : ''}`}>
        {deadlineText}
        {claim.next_follow_up && (
          <>
            {' '}
            Next follow-up: {claim.next_follow_up}.
          </>
        )}
      </div>

      <AISummary claimId={claim.id} />

      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: 16 }}>Payments</h2>
        {claim.payments.length === 0 ? (
          <p className="muted">No payments received yet.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Reference</th>
                <th className="num">Amount</th>
              </tr>
            </thead>
            <tbody>
              {claim.payments.map((p) => (
                <tr key={p.id}>
                  <td>{p.payment_date ?? '—'}</td>
                  <td>{p.reference}</td>
                  <td className="num">{money(p.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: 16 }}>Change status</h2>
        {reopening && (
          <div className="notice warn">
            This claim is closed ({claim.status}). Reopening it requires a reason, so the
            team always knows why it is being worked again.
          </div>
        )}
        {statusError && <div className="notice error">{statusError}</div>}
        <form onSubmit={changeStatus}>
          <div className="form-row inline">
            <div>
              <label htmlFor="new-status">New status</label>
              <select
                id="new-status"
                value={newStatus}
                onChange={(e) => setNewStatus(e.target.value)}
                required
              >
                <option value="">Choose…</option>
                {STATUSES.filter((s) => s !== claim.status).map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
            {reopening && (
              <div>
                <label htmlFor="reopen-reason">Why is this being reopened? (required)</label>
                <input
                  id="reopen-reason"
                  value={reopenReason}
                  onChange={(e) => setReopenReason(e.target.value)}
                  required
                />
              </div>
            )}
          </div>
          <button className="primary" type="submit" disabled={statusBusy || !newStatus}>
            Change status
          </button>
        </form>
        {claim.status_history.length > 0 && (
          <>
            <h3 style={{ fontSize: 14, marginTop: 20 }}>Status history</h3>
            <ul className="timeline">
              {[...claim.status_history].reverse().map((h, i) => (
                <li key={i}>
                  <div className="meta">
                    {h.changed_at?.slice(0, 10)} · {h.changed_by ?? 'import'}
                  </div>
                  {h.from_status ? `${h.from_status} → ` : ''}
                  <strong>{h.to_status}</strong>
                  {h.reason && <span className="muted"> — {h.reason}</span>}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: 16 }}>Work log</h2>
        <p className="muted small">
          Call notes record what a payer's rep said. Reps are often wrong — these notes are
          never treated as the truth about amounts or status.
        </p>
        {claim.activities.length === 0 ? (
          <p className="muted">No work logged yet.</p>
        ) : (
          <ul className="timeline">
            {[...claim.activities].reverse().map((a) => (
              <li key={a.id}>
                <div className="meta">
                  {a.activity_date ?? ''} · {a.type} · {a.author_name}
                  {a.is_corrected && ' · corrected'}
                </div>
                <div>{a.note}</div>
                {a.corrections.map((c, i) => (
                  <div className="correction" key={i}>
                    Corrected by {c.corrected_by ?? 'an analyst'} — {c.reason}
                    <br />
                    Was: <del>{c.previous_note}</del>
                  </div>
                ))}
                {correctingId === a.id ? (
                  <form
                    onSubmit={(e) => correctActivity(a, e)}
                    style={{ marginTop: 10 }}
                  >
                    {correctError && <div className="notice error">{correctError}</div>}
                    <div className="form-row">
                      <label>Corrected note</label>
                      <textarea
                        rows={2}
                        value={correctNote}
                        onChange={(e) => setCorrectNote(e.target.value)}
                        required
                      />
                    </div>
                    <div className="form-row">
                      <label>Why is this being corrected? (required)</label>
                      <input
                        value={correctReason}
                        onChange={(e) => setCorrectReason(e.target.value)}
                        required
                      />
                    </div>
                    <button className="primary" type="submit">
                      Save correction
                    </button>{' '}
                    <button type="button" onClick={() => setCorrectingId(null)}>
                      Cancel
                    </button>
                  </form>
                ) : (
                  <button
                    style={{ marginTop: 8 }}
                    onClick={() => {
                      setCorrectingId(a.id)
                      setCorrectNote(a.note)
                      setCorrectReason('')
                    }}
                  >
                    Correct this entry
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}

        <h3 style={{ fontSize: 14, marginTop: 20 }}>Log work</h3>
        {activityError && <div className="notice error">{activityError}</div>}
        <form onSubmit={logActivity}>
          <div className="form-row inline">
            <div>
              <label htmlFor="activity-type">Type</label>
              <select
                id="activity-type"
                value={activityType}
                onChange={(e) => setActivityType(e.target.value)}
              >
                <option>Call</option>
                <option>Email</option>
                <option>Chat</option>
                <option>Note</option>
              </select>
            </div>
          </div>
          <div className="form-row">
            <label htmlFor="activity-note">What happened?</label>
            <textarea
              id="activity-note"
              rows={3}
              value={activityNote}
              onChange={(e) => setActivityNote(e.target.value)}
              placeholder="e.g. Called the payer. Rep said the appeal is pending review, call back in two weeks."
              required
            />
          </div>
          <button className="primary" type="submit" disabled={activityBusy}>
            {activityBusy ? 'Saving…' : 'Save entry'}
          </button>
        </form>
      </div>
    </div>
  )
}
