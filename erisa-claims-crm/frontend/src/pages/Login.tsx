import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError, login } from '../api'

export function LoginPage() {
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await login(username.trim(), password)
      navigate('/')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not sign in.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-wrap">
      <div className="card">
        <h1>Sign in</h1>
        <p className="muted">Every action in this app is recorded under the analyst who did it.</p>
        {error && <div className="notice error">{error}</div>}
        <form onSubmit={submit}>
          <div className="form-row">
            <label htmlFor="username">Username</label>
            <input
              id="username"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
          </div>
          <div className="form-row">
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          <button className="primary" type="submit" disabled={busy}>
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
        <div className="demo-creds">
          Demo accounts (password <code>demo1234</code>): <code>ana</code>,{' '}
          <code>ben</code>, <code>carla</code>. Change these before any real use.
        </div>
      </div>
    </div>
  )
}
