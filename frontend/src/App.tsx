import { Navigate, Route, Routes } from 'react-router-dom'

import { FullPageSpinner } from './components/feedback'
import { GuestOnly, RequireAuth } from './components/routeGuards'
import { useAuth } from './context/AuthContext'
import { AppHomePage } from './features/dashboard/AppHomePage'
import { ForgotPasswordPage } from './features/auth/pages/ForgotPasswordPage'
import { GoogleCallbackPage } from './features/auth/pages/GoogleCallbackPage'
import { LoginPage } from './features/auth/pages/LoginPage'
import { RegisterPage } from './features/auth/pages/RegisterPage'
import { ResetPasswordPage } from './features/auth/pages/ResetPasswordPage'
import { VerifyEmailPage } from './features/auth/pages/VerifyEmailPage'
import { AppLayout } from './layouts/AppLayout'
import { LegalPlaceholderPage } from './pages/LegalPlaceholderPage'
import { NotFoundPage } from './pages/NotFoundPage'

function RootRedirect() {
  const { status } = useAuth()
  if (status === 'loading') return <FullPageSpinner />
  return <Navigate to={status === 'authenticated' ? '/app' : '/login'} replace />
}

export default function App() {
  return (
    <>
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <Routes>
        <Route path="/" element={<RootRedirect />} />

        <Route element={<GuestOnly />}>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
        </Route>

        {/* Reachable whether or not the user is signed in (links arrive by email). */}
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/auth/google/callback" element={<GoogleCallbackPage />} />
        <Route path="/terms" element={<LegalPlaceholderPage title="Terms of Service" />} />
        <Route path="/privacy" element={<LegalPlaceholderPage title="Privacy Policy" />} />

        <Route element={<RequireAuth />}>
          <Route element={<AppLayout />}>
            <Route path="/app" element={<AppHomePage />} />
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </>
  )
}
