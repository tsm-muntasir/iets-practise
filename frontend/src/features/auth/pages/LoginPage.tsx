import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { Alert, SubmitButton } from '../../../components/feedback'
import { AuthCard } from '../../../components/AuthCard'
import { TextField } from '../../../components/FormField'
import { useAuth } from '../../../context/AuthContext'
import { useFocusFirstError } from '../../../hooks/useFocusFirstError'
import * as authApi from '../../../services/authApi'
import { describeAuthError } from '../../../utils/authMessages'
import { normalizeApiError } from '../../../utils/errors'
import { safeRedirectPath } from '../../../utils/safeRedirect'
import { hasErrors, validateLogin, type LoginField } from '../../../utils/validation'

const FIELD_ORDER: readonly LoginField[] = ['email', 'password']

export function LoginPage() {
  const { signIn, sessionEnded, clearSessionEnded } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const focusFirstError = useFocusFirstError()

  const [form, setForm] = useState({ email: '', password: '' })
  const [errors, setErrors] = useState<Partial<Record<LoginField, string>>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    const found = validateLogin(form)
    setErrors(found)
    if (hasErrors(found)) {
      focusFirstError(found, FIELD_ORDER)
      return
    }
    setBusy(true)
    try {
      await signIn(form.email.trim(), form.password)
      navigate(safeRedirectPath(params.get('next')), { replace: true })
    } catch (error) {
      setFormError(describeAuthError(normalizeApiError(error)))
    } finally {
      setBusy(false)
    }
  }

  async function onGoogle() {
    setFormError(null)
    setBusy(true)
    try {
      // Consent is collected on the register page. If this Google account is new, the server
      // answers "consent_required" and the callback page sends the user there.
      window.location.assign(await authApi.startGoogle(false, false))
    } catch (error) {
      setFormError(describeAuthError(normalizeApiError(error)))
      setBusy(false)
    }
  }

  const ended = sessionEnded || params.get('reason') === 'expired'

  return (
    <AuthCard title="Log in" subtitle="Welcome back. Pick up where you left off.">
      {ended && !formError && (
        <Alert kind="warning">Your session has ended. Please log in again.</Alert>
      )}
      {formError && (
        <Alert kind="danger" focusOnMount>
          {formError}
        </Alert>
      )}
      <form onSubmit={onSubmit} noValidate>
        <TextField
          id="email"
          label="Email"
          type="email"
          autoComplete="email"
          value={form.email}
          onChange={(email) => setForm((f) => ({ ...f, email }))}
          error={errors.email}
          disabled={busy}
        />
        <TextField
          id="password"
          label="Password"
          type="password"
          autoComplete="current-password"
          value={form.password}
          onChange={(password) => setForm((f) => ({ ...f, password }))}
          error={errors.password}
          disabled={busy}
        />
        <div className="d-flex justify-content-end mb-3">
          <Link to="/forgot-password" onClick={clearSessionEnded}>
            Forgot your password?
          </Link>
        </div>
        <SubmitButton busy={busy}>Log in</SubmitButton>
      </form>
      <div className="auth-divider">or</div>
      <button type="button" className="btn btn-outline-primary w-100" onClick={onGoogle} disabled={busy}>
        Continue with Google
      </button>
      <p className="text-center mt-4 mb-0">
        New here? <Link to="/register">Create an account</Link>
      </p>
    </AuthCard>
  )
}
