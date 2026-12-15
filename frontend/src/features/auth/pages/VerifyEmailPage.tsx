import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { Alert, Spinner } from '../../../components/feedback'
import { AuthCard } from '../../../components/AuthCard'
import { useAuth } from '../../../context/AuthContext'
import * as authApi from '../../../services/authApi'
import { describeAuthError } from '../../../utils/authMessages'
import { normalizeApiError } from '../../../utils/errors'

type State = { kind: 'working' } | { kind: 'done' } | { kind: 'failed'; message: string }

export function VerifyEmailPage() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const { status, reloadUser } = useAuth()
  const [state, setState] = useState<State>(token ? { kind: 'working' } : { kind: 'failed', message: 'This link is incomplete. Request a new one.' })
  // The link works once. React StrictMode runs effects twice in development, so guard the call.
  const started = useRef(false)

  useEffect(() => {
    if (!token || started.current) return
    started.current = true
    void (async () => {
      try {
        await authApi.verifyEmail(token)
        setState({ kind: 'done' })
        if (status === 'authenticated') await reloadUser()
      } catch (error) {
        setState({ kind: 'failed', message: describeAuthError(normalizeApiError(error)) })
      }
    })()
  }, [token, status, reloadUser])

  return (
    <AuthCard title="Confirm your email">
      {state.kind === 'working' && <Spinner label="Confirming your email" />}
      {state.kind === 'done' && (
        <>
          <Alert kind="success">Your email address is confirmed.</Alert>
          <Link to={status === 'authenticated' ? '/app' : '/login'} className="btn btn-primary w-100">
            {status === 'authenticated' ? 'Continue' : 'Log in'}
          </Link>
        </>
      )}
      {state.kind === 'failed' && (
        <>
          <Alert kind="danger">{state.message}</Alert>
          <p className="text-muted-sm">
            Log in and choose &ldquo;Resend confirmation email&rdquo; to get a new link.
          </p>
          <Link to="/login" className="btn btn-outline-primary w-100">
            Go to log in
          </Link>
        </>
      )}
    </AuthCard>
  )
}
