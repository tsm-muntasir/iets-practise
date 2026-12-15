import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { Alert, SubmitButton } from '../../components/feedback'
import { TextField } from '../../components/FormField'
import { AsyncView, Card, EmptyState } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { useAsync } from '../../hooks/useAsync'
import { changePassword, listSessions, resendVerification, revokeSession } from '../../services/authApi'
import { describeAuthError } from '../../utils/authMessages'
import { normalizeApiError, passwordProblems } from '../../utils/errors'
import { describeUserAgent, timeAgo } from '../../utils/format'
import { validateChangePassword, type ChangePasswordField } from '../../utils/validation'

export function SecuritySection() {
  return (
    <>
      <EmailCard />
      <PasswordCard />
      <SessionsCard />
    </>
  )
}

function EmailCard() {
  const { user } = useAuth()
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  if (!user || user.email_verified) return null

  async function resend() {
    setBusy(true)
    try {
      toast.success((await resendVerification()).message)
    } catch (error) {
      toast.error(describeAuthError(normalizeApiError(error)))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Confirm your email" className="mb-3">
      <p>We sent a link to {user.email}. Some features need a confirmed address.</p>
      <button type="button" className="btn btn-outline-primary" onClick={resend} disabled={busy}>
        Resend confirmation email
      </button>
    </Card>
  )
}

function PasswordCard() {
  const { user } = useAuth()
  const toast = useToast()
  const [form, setForm] = useState({ currentPassword: '', newPassword: '', confirmPassword: '' })
  const [errors, setErrors] = useState<Partial<Record<ChangePasswordField, string>>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  if (!user) return null

  const set = (key: ChangePasswordField) => (value: string) => setForm((f) => ({ ...f, [key]: value }))

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    const found = validateChangePassword(form, { email: user?.email ?? '', fullName: user?.profile.full_name ?? '' })
    setErrors(found)
    const first = (['currentPassword', 'newPassword', 'confirmPassword'] as const).find((k) => k in found)
    if (first) {
      document.getElementById(first)?.focus()
      return
    }
    setBusy(true)
    try {
      const result = await changePassword(form.currentPassword, form.newPassword)
      setForm({ currentPassword: '', newPassword: '', confirmPassword: '' })
      toast.success(result.message)
    } catch (error) {
      const apiError = normalizeApiError(error)
      if (apiError.code === 'invalid_password') setErrors({ currentPassword: 'That password is not correct.' })
      else if (apiError.code === 'weak_password') setErrors({ newPassword: passwordProblems(apiError).join(' ') || apiError.message })
      else setFormError(describeAuthError(apiError))
    } finally {
      setBusy(false)
    }
  }

  if (!user.has_password) {
    return (
      <Card title="Password" className="mb-3">
        <p className="mb-0">
          You sign in with Google, so this account has no password. To add one, use{' '}
          <Link to="/forgot-password">Forgot password</Link> with your email address.
        </p>
      </Card>
    )
  }

  return (
    <Card title="Password" className="mb-3">
      <form onSubmit={submit} noValidate>
        {formError && <Alert kind="danger" focusOnMount>{formError}</Alert>}
        <TextField id="currentPassword" label="Current password" type="password" autoComplete="current-password" value={form.currentPassword} onChange={set('currentPassword')} error={errors.currentPassword} disabled={busy} />
        <TextField id="newPassword" label="New password" type="password" autoComplete="new-password" value={form.newPassword} onChange={set('newPassword')} error={errors.newPassword} hint="At least 10 characters. Other devices will be logged out." disabled={busy} />
        <TextField id="confirmPassword" label="Confirm new password" type="password" autoComplete="new-password" value={form.confirmPassword} onChange={set('confirmPassword')} error={errors.confirmPassword} disabled={busy} />
        <SubmitButton busy={busy}>Change password</SubmitButton>
      </form>
    </Card>
  )
}

function SessionsCard() {
  const toast = useToast()
  const { data, loading, error, reload } = useAsync(listSessions)
  const [busyId, setBusyId] = useState<string | null>(null)
  const now = new Date()

  async function end(id: string) {
    setBusyId(id)
    try {
      await revokeSession(id)
      toast.success('That device was logged out.')
      reload()
    } catch (e) {
      toast.error(describeAuthError(normalizeApiError(e)))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <Card title="Where you are logged in">
      <AsyncView loading={loading} error={error} onRetry={reload} label="Loading devices">
        {data && data.length === 0 ? (
          <EmptyState title="No active sessions" />
        ) : (
          <ul className="list-unstyled mb-0">
            {data?.map((s) => (
              <li key={s.id} className="session-row d-flex flex-wrap justify-content-between align-items-center gap-2">
                <div>
                  <span className="fw-semibold">{describeUserAgent(s.user_agent)}</span>
                  {s.current && <span className="badge text-bg-primary ms-2">This device</span>}
                  <div className="small text-muted-sm">
                    {s.ip ?? 'Unknown address'} · last active {timeAgo(s.last_used_at, now)}
                  </div>
                </div>
                {!s.current && (
                  <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => end(s.id)} disabled={busyId === s.id}>
                    Log out
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </AsyncView>
    </Card>
  )
}
