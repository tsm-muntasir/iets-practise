import { useState } from 'react'

import { Alert } from '../../components/feedback'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import * as authApi from '../../services/authApi'
import { describeAuthError } from '../../utils/authMessages'
import { normalizeApiError } from '../../utils/errors'

/**
 * Phase 1 landing screen for signed-in users. It shows real account data from the API.
 * The personalised dashboard (progress, reports, recommendations) is Phase 2 and later,
 * and it is intentionally not faked here.
 */
export function AppHomePage() {
  const { user } = useAuth()
  const toast = useToast()
  const [resending, setResending] = useState(false)

  if (!user) return null

  async function resend() {
    setResending(true)
    try {
      const result = await authApi.resendVerification()
      toast.success(result.message)
    } catch (error) {
      toast.error(describeAuthError(normalizeApiError(error)))
    } finally {
      setResending(false)
    }
  }

  return (
    <>
      {!user.email_verified && (
        <Alert kind="warning">
          Please confirm your email address ({user.email}). Some features need a confirmed address.{' '}
          <button type="button" className="btn btn-link p-0 align-baseline" onClick={resend} disabled={resending}>
            Resend confirmation email
          </button>
        </Alert>
      )}
      <div className="app-card">
        <h1 className="h3">Hello, {user.profile.full_name}</h1>
        <p className="text-muted-sm mb-3">You are signed in as {user.email}.</p>
        {!user.onboarding_completed && (
          <Alert kind="info">Setting up your learning goals comes next. That step is not built yet.</Alert>
        )}
        <p className="mb-0 text-muted-sm">
          Your dashboard, IELTS mock tests and AI tutor will appear here as they are built.
        </p>
      </div>
    </>
  )
}
