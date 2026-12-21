import { useEffect, useState } from 'react'
import { ApiError, api, money, type AIStatus, type Dashboard } from '../api'

export function DashboardPage() {
  const [dash, setDash] = useState<Dashboard | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const [narrative, setNarrative] = useState<string | null>(null)
  const [narrativeError, setNarrativeError] = useState('')
  const [narrativeBusy, setNarrativeBusy] = useState(false)
  const [aiStatus, setAiStatus] = useState<AIStatus | null>(null)

  useEffect(() => {
    api('/dashboard')
      .then(setDash)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false))
    api('/ai/status').then(setAiStatus).catch(() => undefined)
  }, [])

  async function generateNarrative() {
    setNarrativeBusy(true)
    setNarrativeError('')
    try {
      const data = await api('/ai/dashboard-narrative', { method: 'POST' })
      setNarrative(data.text)
    } catch (err) {
      setNarrativeError(err instanceof ApiError ? err.message : 'The narrative could not be generated.')
    } finally {
      setNarrativeBusy(false)
    }
  }

  if (loading) return <p className="muted">Loading the dashboard…</p>
  if (error) return <div className="notice error">{error}</div>
  if (!dash) return <div className="notice error">Dashboard not available.</div>

  const maxMonth = Math.max(...dash.recovered_over_time.map((m) => m.total), 1)
  const monthName = new Date(`${dash.as_of}T00:00:00`).toLocaleString('en-US', {
    month: 'long',
    year: 'numeric',
  })

  return (
    <div>
      <h1>Recovery dashboard</h1>
      <p className="lede">
        Money recovered, as of {dash.as_of}. Every figure here comes from payments that
        actually arrived — never from what someone said would arrive.
      </p>

      <div className="grid4">
        <div className="stat">
          <div className="label">Recovered in {monthName}</div>
          <div className="value">{money(dash.recovered_this_month)}</div>
          <div className="sub">{dash.recovered_this_month_count} payments</div>
        </div>
        <div className="stat">
          <div className="label">Still owed on open claims</div>
          <div className="value">{money(dash.total_still_owed)}</div>
          <div className="sub">{dash.open_claims} open claims</div>
        </div>
        <div className="stat">
          <div className="label">Appeal deadlines within 14 days</div>
          <div className="value">{dash.deadlines_within_14_days}</div>
        </div>
        <div className={`stat ${dash.deadlines_passed > 0 ? 'danger' : ''}`}>
          <div className="label">Appeal deadlines passed</div>
          <div className="value">{dash.deadlines_passed}</div>
          <div className="sub">The appeal window has closed on these</div>
        </div>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: 16 }}>AI narrative</h2>
        {narrative ? (
          <p style={{ whiteSpace: 'pre-wrap' }}>{narrative}</p>
        ) : (
          <p className="muted small">
            A short written summary of this dashboard, generated from the numbers above.
            {aiStatus && !aiStatus.configured && (
              <>
                {' '}
                <strong>Not available right now:</strong> {aiStatus.detail}
              </>
            )}
          </p>
        )}
        {narrativeError && <div className="notice warn">{narrativeError}</div>}
        <button className="primary" onClick={generateNarrative} disabled={narrativeBusy}>
          {narrativeBusy ? 'Writing…' : narrative ? 'Regenerate narrative' : 'Write narrative'}
        </button>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: 16 }}>Recovered over time</h2>
        <div className="bars">
          {dash.recovered_over_time.map((m) => (
            <div className="bar-col" key={m.month} title={`${m.month}: ${money(m.total)}`}>
              <div className="bar" style={{ height: `${Math.max((m.total / maxMonth) * 110, 2)}px` }} />
              <div className="blabel">{m.month.slice(5)}</div>
            </div>
          ))}
        </div>
        <p className="small muted">
          Monthly totals for the last 12 months. Hover a bar for the exact figure.
        </p>
        <table>
          <thead>
            <tr>
              <th>Month</th>
              <th className="num">Recovered</th>
            </tr>
          </thead>
          <tbody>
            {[...dash.recovered_over_time].reverse().map((m) => (
              <tr key={m.month}>
                <td>{m.month}</td>
                <td className="num">{money(m.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: 16 }}>Recovered by hospital</h2>
        <table>
          <thead>
            <tr>
              <th>Hospital</th>
              <th className="num">Claims with payments</th>
              <th className="num">Recovered</th>
            </tr>
          </thead>
          <tbody>
            {dash.by_hospital.map((row) => (
              <tr key={row.hospital}>
                <td>{row.hospital}</td>
                <td className="num">{row.claim_count}</td>
                <td className="num">{money(row.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: 16 }}>Recovered by payer</h2>
        <table>
          <thead>
            <tr>
              <th>Payer</th>
              <th className="num">Claims with payments</th>
              <th className="num">Recovered</th>
            </tr>
          </thead>
          <tbody>
            {dash.by_payer.map((row) => (
              <tr key={row.payer}>
                <td>{row.payer}</td>
                <td className="num">{row.claim_count}</td>
                <td className="num">{money(row.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
