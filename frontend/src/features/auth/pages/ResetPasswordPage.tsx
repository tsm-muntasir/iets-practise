import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { Alert, SubmitButton } from '../../../components/feedback'
import { AuthCard } from '../../../components/AuthCard'
import { TextField } from '../../../components/FormField'
import { useFocusFirstError } from '../../../hooks/useFocusFirstError'
import * as authApi from '../../../services/authApi'
import { describeAuthError } from '../../../utils/authMessages'
import { normalizeApiError, passwordProblems } from '../../../utils/errors'
import { hasErrors, validateReset, type ResetField } from '../../../utils/validation'

const FIELD_ORDER: readonly ResetField[] = ['password', 'confirmPassword']

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const focusFirstError = useFocusFirstError()
  const [form, setForm] = useState({ password: '', confirmPassword: '' })
  const [errors, setErrors] = useState<Partial<Record<ResetField, string>>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [linkInvalid, setLinkInvalid] = useState(false)
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!token) return
    setFormError(null)
    setLinkInvalid(false)
    const found = validateReset(form)
    setErrors(found)
    if (hasErrors(found)) {
      focusFirstError(found, FIELD_ORDER)
      return
    }
    setBusy(true)
    try {
      await authApi.resetPassword(token, form.password)
      setDone(true)
    } catch (error) {
      const apiError = normalizeApiError(error)
      if (apiError.code === 'weak_password') {
        setErrors({ password: passwordProblems(apiError).join(' ') || apiError.message })
        focusFirstError({ password: true }, FIELD_ORDER)
      } else {
        setLinkInvalid(apiError.code === 'invalid_token')
        setFormError(describeAuthError(apiError))
      }
    } finally {
      setBusy(false)
    }
  }

  if (!token) {
    return (
      <AuthCard title="Reset your password">
        <Alert kind="danger">This link is incomplete. Request a new one.</Alert>
        <Link to="/forgot-password" className="btn btn-primary w-100">
          Request a new link
        </Link>
      </AuthCard>
    )
  }

  if (done) {
    return (
      <AuthCard title="Password changed">
        <Alert kind="success">Your password has been changed. You have been logged out everywhere for safety.</Alert>
        <Link to="/login" className="btn btn-primary w-100">
          Log in
        </Link>
      </AuthCard>
    )
  }

  return (
    <AuthCard title="Choose a new password">
      {formError && (
        <Alert kind="danger" focusOnMount>
          {formError} {linkInvalid && <Link to="/forgot-password">Request a new link.</Link>}
        </Alert>
      )}
      <form onSubmit={onSubmit} noValidate>
        <TextField
          id="password"
          label="New password"
          type="password"
          autoComplete="new-password"
          value={form.password}
          onChange={(password) => setForm((f) => ({ ...f, password }))}
          error={errors.password}
          hint="At least 10 characters."
          disabled={busy}
        />
        <TextField
          id="confirmPassword"
          label="Confirm new password"
          type="password"
          autoComplete="new-password"
          value={form.confirmPassword}
          onChange={(confirmPassword) => setForm((f) => ({ ...f, confirmPassword }))}
          error={errors.confirmPassword}
          disabled={busy}
        />
        <SubmitButton busy={busy}>Change password</SubmitButton>
      </form>
    </AuthCard>
  )
}

