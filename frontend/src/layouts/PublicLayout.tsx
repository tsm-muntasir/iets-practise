import { useState } from 'react'
import { Link, NavLink, Outlet } from 'react-router-dom'

import { useAuth } from '../context/AuthContext'
import { AFFILIATION_NOTICE, SCORE_DISCLAIMER } from '../content/marketing'

import '../styles/public.css'

const LINKS = [
  { to: '/features', label: 'Features' },
  { to: '/ielts', label: 'IELTS preparation' },
  { to: '/pricing', label: 'Pricing' },
  { to: '/about', label: 'About' },
  { to: '/contact', label: 'Contact' },
] as const

export function PublicLayout() {
  const { status } = useAuth()
  const [open, setOpen] = useState(false)
  const close = () => setOpen(false)

  return (
    <div className="public-shell">
      <header className="public-header">
        <nav className="container d-flex align-items-center justify-content-between py-3" aria-label="Main">
          <Link to="/" className="auth-brand mb-0" onClick={close}>
            <span className="auth-brand-mark" aria-hidden="true" />
            SpeakMaster AI
          </Link>
          <button
            type="button"
            className="btn btn-outline-secondary d-lg-none"
            aria-expanded={open}
            aria-controls="public-menu"
            onClick={() => setOpen((v) => !v)}
          >
            Menu
          </button>
          <div id="public-menu" className={`public-menu ${open ? 'open' : ''}`}>
            <ul className="list-unstyled d-lg-flex gap-4 mb-0 align-items-lg-center">
              {LINKS.map((l) => (
                <li key={l.to}>
                  <NavLink to={l.to} className="public-link" onClick={close}>
                    {l.label}
                  </NavLink>
                </li>
              ))}
            </ul>
            <div className="d-flex gap-2 mt-3 mt-lg-0">
              {status === 'authenticated' ? (
                <Link to="/app" className="btn btn-primary" onClick={close}>
                  Open app
                </Link>
              ) : (
                <>
                  <Link to="/login" className="btn btn-outline-primary" onClick={close}>
                    Log in
                  </Link>
                  <Link to="/register" className="btn btn-primary" onClick={close}>
                    Get started
                  </Link>
                </>
              )}
            </div>
          </div>
        </nav>
      </header>

      <main id="main" tabIndex={-1}>
        <Outlet />
      </main>

      <footer className="public-footer">
        <div className="container py-5">
          <div className="row g-4">
            <div className="col-lg-5">
              <p className="fw-semibold mb-2">SpeakMaster AI</p>
              <p className="small mb-2">{SCORE_DISCLAIMER}</p>
              <p className="small mb-0">{AFFILIATION_NOTICE}</p>
            </div>
            <div className="col-6 col-lg-3">
              <p className="fw-semibold mb-2">Product</p>
              <ul className="list-unstyled small mb-0">
                {LINKS.map((l) => (
                  <li key={l.to}>
                    <Link to={l.to}>{l.label}</Link>
                  </li>
                ))}
              </ul>
            </div>
            <div className="col-6 col-lg-4">
              <p className="fw-semibold mb-2">Legal (drafts)</p>
              <ul className="list-unstyled small mb-0">
                <li><Link to="/terms">Terms of Service</Link></li>
                <li><Link to="/privacy">Privacy Policy</Link></li>
                <li><Link to="/cookies">Cookie Policy</Link></li>
                <li><Link to="/data-retention">Data Retention Policy</Link></li>
              </ul>
            </div>
          </div>
        </div>
      </footer>
    </div>
  )
}
