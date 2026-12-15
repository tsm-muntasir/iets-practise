import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { Alert, SubmitButton } from '../../../components/feedback'
import { AuthCard } from '../../../components/AuthCard'
import { CheckboxField, TextField } from '../../../components/FormField'
import { useFocusFirstError } from '../../../hooks/useFocusFirstError'
import * as authApi from '../../../services/authApi'
import { describeAuthError } from '../../../utils/authMessages'
import { normalizeApiError, passwordProblems } from '../../../utils/errors'
import { hasErrors, validateConsent, validateRegister, type RegisterField, type RegisterForm } from '../../../utils/validation'

const FIELD_ORDER: readonly RegisterField[] = [
  'fullName',
  'email',
  'password',
  'confirmPassword',
  'acceptTerms',
  'confirmAge',
]

const EMPTY: RegisterForm = {
  fullName: '',
  email: '',
  password: '',
  confirmPassword: '',
  acceptTerms: false,
  confirmAge: false,
}

export function RegisterPage() {
  const focusFirstError = useFocusFirstError()
  const [form, setForm] = useState<RegisterForm>(EMPTY)
  const [errors, setErrors] = useState<Partial<Record<RegisterField, string>>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  const set = <K extends keyof RegisterForm>(key: K) => (value: RegisterForm[K]) =>
    setForm((f) => ({ ...f, [key]: value }))

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    const found = validateRegister(form)
    setErrors(found)
    if (hasErrors(found)) {
      focusFirstError(found, FIELD_ORDER)
      return
    }
    setBusy(true)
    try {
      await authApi.register({
        email: form.email.trim(),
        password: form.password,
        full_name: form.fullName.trim(),
        accept_terms: form.acceptTerms,
        confirm_age: form.confirmAge,
      })
      setDone(true)
    } catch (error) {
      const apiError = normalizeApiError(error)
      if (apiError.code === 'weak_password') {
        setErrors({ password: passwordProblems(apiError).join(' ') || apiError.message })
        focusFirstError({ password: true }, FIELD_ORDER)
      } else {
        setFormError(describeAuthError(apiError))
      }
    } finally {
      setBusy(false)
    }
  }

  async function onGoogle() {
    // Google sign-up needs both consents ticked, the same as the email form.
    const missing = validateConsent(form)
    if (hasErrors(missing)) {
      setErrors(missing)
      focusFirstError(missing, FIELD_ORDER)
      return
    }
    setBusy(true)
    setFormError(null)
    try {
      window.location.assign(await authApi.startGoogle(form.acceptTerms, form.confirmAge))
    } catch (error) {
      setFormError(describeAuthError(normalizeApiError(error)))
      setBusy(false)
    }
  }

  if (done) {
    return (
      <AuthCard title="Check your email">
        <Alert kind="success">
          If this address can be registered, we have sent you an email with the next step. It can take a minute to arrive.
        </Alert>
        <p className="text-muted-sm">
          The link in the email confirms your address. You can log in now and finish setting up while you wait.
        </p>
        <Link to="/login" className="btn btn-primary w-100">
          Go to log in
        </Link>
      </AuthCard>
    )
  }

  return (
    <AuthCard title="Create your account" subtitle="Practise speaking English with an AI tutor, any time.">
      {formError && (
        <Alert kind="danger" focusOnMount>
          {formError}
        </Alert>
      )}
      <form onSubmit={onSubmit} noValidate>
        <TextField id="fullName" label="Full name" autoComplete="name" value={form.fullName} onChange={set('fullName')} error={errors.fullName} disabled={busy} />
        <TextField id="email" label="Email" type="email" autoComplete="email" value={form.email} onChange={set('email')} error={errors.email} disabled={busy} />
        <TextField
          id="password"
          label="Password"
          type="password"
          autoComplete="new-password"
          value={form.password}
          onChange={set('password')}
          error={errors.password}
          hint="At least 10 characters. A few random words work well."
          disabled={busy}
        />
        <TextField
          id="confirmPassword"
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          value={form.confirmPassword}
          onChange={set('confirmPassword')}
          error={errors.confirmPassword}
          disabled={busy}
        />
        <CheckboxField
          id="acceptTerms"
          label={
            <>
              I accept the <Link to="/terms">Terms</Link> and <Link to="/privacy">Privacy Policy</Link>.
            </>
          }
          checked={form.acceptTerms}
          onChange={set('acceptTerms')}
          error={errors.acceptTerms}
          disabled={busy}
        />
        <CheckboxField
          id="confirmAge"
          label="I am 16 years old or older."
          checked={form.confirmAge}
          onChange={set('confirmAge')}
          error={errors.confirmAge}
          disabled={busy}
        />
        <SubmitButton busy={busy}>Create account</SubmitButton>
      </form>
      <div className="auth-divider">or</div>
      <button type="button" className="btn btn-outline-primary w-100" onClick={onGoogle} disabled={busy}>
        Sign up with Google
      </button>
      <p className="text-center mt-4 mb-0">
        Already have an account? <Link to="/login">Log in</Link>
      </p>
    </AuthCard>
  )
}
