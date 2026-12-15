import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { useAuth } from '../context/AuthContext'
import { FullPageSpinner } from './feedback'

/** UI guard only. The API enforces access, this just avoids showing screens that would fail. */
export function RequireAuth() {
  const { status } = useAuth()
  const location = useLocation()
  if (status === 'loading') return <FullPageSpinner />
  if (status === 'anonymous') {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  return <Outlet />
}

/** Login and register pages bounce signed-in users to the app. */
export function GuestOnly() {
  const { status } = useAuth()
  if (status === 'loading') return <FullPageSpinner />
  if (status === 'authenticated') return <Navigate to="/app" replace />
  return <Outlet />
}

/**
 * New learners finish onboarding first, because the dashboard is built from their answers. Settings
 * stays reachable so they can still change a password or delete the account.
 */
export function RequireOnboarded() {
  const { user } = useAuth()
  const location = useLocation()
  if (user && !user.onboarding_completed && !location.pathname.startsWith('/app/settings')) {
    return <Navigate to="/app/onboarding" replace />
  }
  return <Outlet />
}
