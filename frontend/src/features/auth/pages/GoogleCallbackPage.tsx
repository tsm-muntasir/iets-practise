import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { Alert, Spinner } from '../../../components/feedback'
import { AuthCard } from '../../../components/AuthCard'
import { useAuth } from '../../../context/AuthContext'
import { describeAuthError } from '../../../utils/authMessages'
import { normalizeApiError } from '../../../utils/errors'

export function GoogleCallbackPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const { signInWithGoogle } = useAuth()
  const [error, setError] = useState<{ message: string; needsConsent: boolean } | null>(null)
  // The authorization code works once, and StrictMode runs effects twice in development.
  const started = useRef(false)

  const code = params.get('code')
  const state = params.get('state')
  const denied = params.get('error')

  useEffect(() => {
    if (started.current) return
    started.current = true
    if (denied || !code || !state) {
      setError({ message: 'Google sign-in was cancelled or did not complete.', needsConsent: false })
      return
    }
    void (async () => {
      try {
        await signInWithGoogle(code, state)
        navigate('/app', { replace: true })
      } catch (e) {
        const apiError = normalizeApiError(e)
        setError({ message: describeAuthError(apiError), needsConsent: apiError.code === 'consent_required' })
      }
    })()
  }, [code, state, denied, signInWithGoogle, navigate])

  return (
    <AuthCard title="Signing you in">
      {!error && <Spinner label="Completing Google sign-in" />}
      {error && (
        <>
          <Alert kind="danger" focusOnMount>
            {error.message}
          </Alert>
          <Link to={error.needsConsent ? '/register' : '/login'} className="btn btn-primary w-100">
            {error.needsConsent ? 'Create an account' : 'Back to log in'}
          </Link>
        </>
      )}
    </AuthCard>
  )
}
