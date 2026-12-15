import { useState } from 'react'
import { Link, Outlet, useNavigate } from 'react-router-dom'

import { useAuth } from '../context/AuthContext'

import '../styles/app.css'

/** Minimal signed-in shell for Phase 1. The full sidebar navigation arrives with Phase 2. */
export function AppLayout() {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)

  async function onSignOut() {
    setBusy(true)
    await signOut()
    navigate('/login', { replace: true })
  }

  return (
    <>
      <header className="app-topbar">
        <nav className="container d-flex align-items-center justify-content-between py-2" aria-label="Main">
          <Link to="/app" className="auth-brand mb-0">
            <span className="auth-brand-mark" aria-hidden="true" />
            SpeakMaster AI
          </Link>
          <div className="d-flex align-items-center gap-3">
            <span className="text-muted-sm d-none d-sm-inline">{user?.email}</span>
            <button type="button" className="btn btn-outline-primary btn-sm" onClick={onSignOut} disabled={busy}>
              Log out
            </button>
          </div>
        </nav>
      </header>
      <main id="main" className="app-main" tabIndex={-1}>
        <Outlet />
      </main>
    </>
  )
}
