import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { Alert, SubmitButton } from '../../../components/feedback'
import { AuthCard } from '../../../components/AuthCard'
import { TextField } from '../../../components/FormField'
import * as authApi from '../../../services/authApi'
import { describeAuthError } from '../../../utils/authMessages'
import { normalizeApiError } from '../../../utils/errors'
import { validateEmail } from '../../../utils/validation'

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [error, setError] = useState<string | undefined>()
  const [formError, setFormError] = useState<string | null>(null)
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    const problem = validateEmail(email)
    setError(problem)
    if (problem) {
      document.getElementById('email')?.focus()
      return
    }
    setBusy(true)
    try {
      await authApi.forgotPassword(email.trim())
      setSent(true)
    } catch (e) {
      setFormError(describeAuthError(normalizeApiError(e)))
    } finally {
      setBusy(false)
    }
  }

  if (sent) {
    return (
      <AuthCard title="Check your email">
        <Alert kind="success">If an account exists for that address, we have sent a link to reset the password.</Alert>
        <p className="text-muted-sm">The link works once and expires in an hour.</p>
        <Link to="/login" className="btn btn-primary w-100">
          Back to log in
        </Link>
      </AuthCard>
    )
  }

  return (
    <AuthCard title="Reset your password" subtitle="Enter your email and we will send you a link.">
      {formError && (
        <Alert kind="danger" focusOnMount>
          {formError}
        </Alert>
      )}
      <form onSubmit={onSubmit} noValidate>
        <TextField id="email" label="Email" type="email" autoComplete="email" value={email} onChange={setEmail} error={error} disabled={busy} />
        <SubmitButton busy={busy}>Send reset link</SubmitButton>
      </form>
      <p className="text-center mt-4 mb-0">
        <Link to="/login">Back to log in</Link>
      </p>
    </AuthCard>
  )
}
