import { NavLink, Outlet } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'

const links = [
  { to: '/', label: 'Bots', end: true },
  { to: '/schedules', label: 'Schedules' },
  { to: '/approvals', label: 'Approvals' },
  { to: '/action-log', label: 'Action log' },
]

export function Layout() {
  const { username, logout } = useAuth()

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand-block">
          <p className="eyebrow">Marketing automation</p>
          <NavLink to="/" className="brand">
            Signalworks Ops
          </NavLink>
        </div>
        <nav className="nav">
          {links.map((l) => (
            <NavLink key={l.to} to={l.to} end={l.end} className={({ isActive }) => (isActive ? 'nav-link active' : 'nav-link')}>
              {l.label}
            </NavLink>
          ))}
        </nav>
        <div className="session">
          <span className="session-user">{username}</span>
          <button type="button" className="btn ghost" onClick={logout}>
            Sign out
          </button>
        </div>
      </header>
      <main className="main">
        <Outlet />
      </main>
    </div>
  )
}
