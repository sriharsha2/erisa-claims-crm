import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { getAnalyst, signOut } from '../api'

export function Layout() {
  const analyst = getAnalyst()
  const navigate = useNavigate()
  return (
    <div>
      <header className="topbar">
        <div className="brand">
          ERISA Recovery <span>· Claims CRM</span>
        </div>
        <nav>
          <NavLink to="/" end>Work queue</NavLink>
          <NavLink to="/dashboard">Recovery dashboard</NavLink>
          <NavLink to="/import">Import files</NavLink>
        </nav>
        <span className="who">Signed in as {analyst?.name ?? 'analyst'}</span>
        <button
          className="linklike"
          onClick={() => {
            signOut()
            navigate('/login')
          }}
        >
          Sign out
        </button>
      </header>
      <main className="page">
        <Outlet />
      </main>
    </div>
  )
}

export function BackLink() {
  return (
    <p>
      <Link to="/">← Back to work queue</Link>
    </p>
  )
}
