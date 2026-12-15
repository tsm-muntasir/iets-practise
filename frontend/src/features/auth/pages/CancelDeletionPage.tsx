import { useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { AuthCard } from '../../../components/AuthCard'
import { Alert, Spinner } from '../../../components/feedback'
import * as authApi from '../../../services/authApi'
import { describeAuthError } from '../../../utils/authMessages'
import { normalizeApiError } from '../../../utils/errors'

type State = { kind: 'ready' } | { kind: 'working' } | { kind: 'done' } | { kind: 'failed'; message: string }

/** The link in the deletion email lands here. The user clicks to confirm, so a mail scanner that opens the link cannot cancel anything. */
export function CancelDeletionPage() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const [state, setState] = useState<State>(token ? { kind: 'ready' } : { kind: 'failed', message: 'This link is incomplete.' })
  const started = useRef(false)

  async function cancel() {
    if (!token || started.current) return
    started.current = true
    setState({ kind: 'working' })
    try {
      await authApi.cancelDeletion(token)
      setState({ kind: 'done' })
    } catch (error) {
      started.current = false
      setState({ kind: 'failed', message: describeAuthError(normalizeApiError(error)) })
    }
  }

  return (
    <AuthCard title="Cancel account deletion">
      {state.kind === 'ready' && (
        <>
          <p>Your account is scheduled for deletion. Cancel the deletion to keep your account and your data.</p>
          <button type="button" className="btn btn-primary w-100" onClick={cancel}>
            Keep my account
          </button>
        </>
      )}
      {state.kind === 'working' && <Spinner label="Restoring your account" />}
      {state.kind === 'done' && (
        <>
          <Alert kind="success">Your account has been restored.</Alert>
          <Link to="/login" className="btn btn-primary w-100">Log in</Link>
        </>
      )}
      {state.kind === 'failed' && (
        <>
          <Alert kind="danger">{state.message}</Alert>
          <Link to="/login" className="btn btn-outline-primary w-100">Go to log in</Link>
        </>
      )}
    </AuthCard>
  )
}
