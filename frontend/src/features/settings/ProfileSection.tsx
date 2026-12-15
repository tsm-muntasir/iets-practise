import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { Alert, SubmitButton } from '../../components/feedback'
import { SelectField, TextField } from '../../components/FormField'
import { Card } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { updatePreferences, updateProfile } from '../../services/usersApi'
import type { Accent } from '../../types/api'
import { describeAuthError } from '../../utils/authMessages'
import { normalizeApiError } from '../../utils/errors'
import { dailyGoalText, levelLabel, targetBandText } from '../../utils/dashboard'

const ACCENTS: ReadonlyArray<{ value: Accent; label: string }> = [
  { value: 'en-GB', label: 'British English' },
  { value: 'en-US', label: 'American English' },
]

const RETENTION_OPTIONS = [
  { value: '0', label: 'Do not keep recordings' },
  { value: '30', label: '30 days' },
  { value: '90', label: '90 days (default)' },
  { value: '180', label: '180 days' },
  { value: '365', label: '1 year' },
]

export function ProfileSection() {
  const { user, reloadUser } = useAuth()
  const toast = useToast()
  const [name, setName] = useState(user?.profile.full_name ?? '')
  const [nameError, setNameError] = useState<string | undefined>()
  const [accent, setAccent] = useState<Accent>(user?.preferences.accent ?? 'en-GB')
  const [retention, setRetention] = useState(String(user?.preferences.recording_retention_days ?? 90))
  const [reminders, setReminders] = useState(user?.preferences.email_reminders ?? true)
  const [busy, setBusy] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  if (!user) return null
  const p = user.profile

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    const trimmed = name.trim()
    if (!trimmed) {
      setNameError('Enter your name.')
      document.getElementById('profile-name')?.focus()
      return
    }
    setNameError(undefined)
    setBusy(true)
    try {
      await updateProfile({ full_name: trimmed })
      await updatePreferences({ accent, recording_retention_days: Number(retention), email_reminders: reminders })
      await reloadUser()
      toast.success('Your settings were saved.')
    } catch (error) {
      setFormError(describeAuthError(normalizeApiError(error)))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <Card title="Profile and preferences">
        {formError && <Alert kind="danger" focusOnMount>{formError}</Alert>}
        <form onSubmit={save} noValidate>
          <TextField id="profile-name" label="Full name" autoComplete="name" value={name} onChange={setName} error={nameError} disabled={busy} />
          <div className="mb-3">
            <span className="form-label fw-semibold d-block">Email</span>
            <span>{user.email}</span>
            <span className={`badge ms-2 ${user.email_verified ? 'text-bg-success' : 'text-bg-warning'}`}>
              {user.email_verified ? 'Confirmed' : 'Not confirmed'}
            </span>
          </div>
          <SelectField
            id="accent"
            label="Preferred accent for practice"
            value={accent}
            onChange={(v) => setAccent(v as Accent)}
            options={ACCENTS}
            hint="Used for reference voices and pronunciation feedback. Where feedback is only available for the other accent, we label it."
            disabled={busy}
          />
          <SelectField
            id="retention"
            label="Keep my recordings for"
            value={retention}
            onChange={setRetention}
            options={RETENTION_OPTIONS}
            hint="Recordings are deleted automatically when this period ends. You can also delete them yourself."
            disabled={busy}
          />
          <div className="form-check mb-3">
            <input id="reminders" type="checkbox" className="form-check-input" checked={reminders} onChange={(e) => setReminders(e.target.checked)} disabled={busy} />
            <label htmlFor="reminders" className="form-check-label">Send me practice reminders by email</label>
          </div>
          <SubmitButton busy={busy}>Save changes</SubmitButton>
        </form>
      </Card>

      <Card title="Learning plan" className="mt-3">
        <dl className="row mb-3">
          <dt className="col-sm-4">English level</dt><dd className="col-sm-8">{levelLabel(p.current_level)}</dd>
          <dt className="col-sm-4">First language</dt><dd className="col-sm-8">{p.native_language ?? 'Not set'}</dd>
          <dt className="col-sm-4">Target band</dt><dd className="col-sm-8">{targetBandText(p.target_band)}</dd>
          <dt className="col-sm-4">Exam date</dt><dd className="col-sm-8">{p.exam_date ?? 'Not set'}</dd>
          <dt className="col-sm-4">Daily study time</dt><dd className="col-sm-8">{dailyGoalText(p.daily_minutes)}</dd>
        </dl>
        <Link to="/app/onboarding" className="btn btn-outline-primary">Edit learning plan</Link>
      </Card>
    </>
  )
}
