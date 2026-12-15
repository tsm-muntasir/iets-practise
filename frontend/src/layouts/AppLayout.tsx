import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'

import { ComingSoonBadge } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { APP_MODULES } from '../content/navigation'

import '../styles/app.css'

/** Signed-in shell: sidebar on large screens, a slide-over menu on small ones. */
export function AppLayout() {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  const [busy, setBusy] = useState(false)

  // Close the menu after navigating, and on Escape.
  useEffect(() => setMenuOpen(false), [location.pathname])
  useEffect(() => {
    if (!menuOpen) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setMenuOpen(false)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [menuOpen])

  async function onSignOut() {
    setBusy(true)
    await signOut()
    navigate('/login', { replace: true })
  }

  return (
    <div className="app-shell">
      <aside id="app-sidebar" className={`app-sidebar ${menuOpen ? 'open' : ''}`} aria-label="Sidebar">
        <Link to="/app" className="auth-brand sidebar-brand">
          <span className="auth-brand-mark" aria-hidden="true" />
          SpeakMaster AI
        </Link>
        <nav aria-label="Main">
          <ul className="list-unstyled mb-0">
            {APP_MODULES.map((m) => (
              <li key={m.id}>
                <NavLink to={m.path} end={m.path === '/app'} className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}>
                  <span>{m.label}</span>
                  {m.phase !== null && <ComingSoonBadge />}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </aside>
      {menuOpen && <div className="sidebar-scrim" onClick={() => setMenuOpen(false)} aria-hidden="true" />}

      <div className="app-content">
        <header className="app-topbar">
          <div className="d-flex align-items-center justify-content-between px-3 py-2">
            <button
              type="button"
              className="btn btn-outline-secondary d-lg-none"
              aria-expanded={menuOpen}
              aria-controls="app-sidebar"
              onClick={() => setMenuOpen((v) => !v)}
            >
              Menu
            </button>
            <div className="ms-auto d-flex align-items-center gap-3">
              <span className="text-muted-sm d-none d-sm-inline">{user?.email}</span>
              <button type="button" className="btn btn-outline-primary btn-sm" onClick={onSignOut} disabled={busy}>
                Log out
              </button>
            </div>
          </div>
        </header>
        <main id="main" className="app-main" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  )
}
