import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { ChoiceGroup, MultiChoiceGroup, SelectField } from '../../components/FormField'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { completeOnboarding } from '../../services/usersApi'
import { describeAuthError } from '../../utils/authMessages'
import { normalizeApiError } from '../../utils/errors'
import {
  DAILY_MINUTES,
  EMPTY_ONBOARDING,
  GOALS,
  IELTS_MODULES,
  IELTS_STATUSES,
  LEVELS,
  NATIVE_LANGUAGES,
  STEPS,
  TARGET_BANDS,
  formFromMe,
  isPlanningIelts,
  toOnboardingBody,
  toggleGoal,
  validateOnboardingStep,
  type OnboardingField,
  type OnboardingForm,
} from '../../utils/onboarding'

/** Text inputs have an id equal to the field name. Radio groups only share a name, so focus the first radio. */
function focusField(name: string) {
  const target = document.getElementById(name) ?? document.querySelector<HTMLElement>(`[name="${name}"]`)
  target?.focus()
}

const MINUTE_LABELS: Record<number, string> = { 5: '5 minutes', 10: '10 minutes', 15: '15 minutes', 30: '30 minutes', 60: '1 hour' }

/**
 * Four short steps that collect the nine onboarding facts. Answers are validated per step, saved in one
 * request at the end, and pre-filled from the saved profile, so the same screen edits an existing plan.
 */
export function OnboardingPage() {
  const { user, reloadUser } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const editing = user?.onboarding_completed ?? false
  const [form, setForm] = useState<OnboardingForm>(() => (user ? formFromMe(user) : EMPTY_ONBOARDING))
  const [step, setStep] = useState(0)
  const [errors, setErrors] = useState<Partial<Record<OnboardingField, string>>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const headingRef = useRef<HTMLHeadingElement>(null)

  // Move focus to the step heading when the step changes, so screen-reader users know where they are.
  useEffect(() => {
    headingRef.current?.focus()
  }, [step])

  const set = <K extends keyof OnboardingForm>(key: K, value: OnboardingForm[K]) => {
    setForm((f) => ({ ...f, [key]: value }))
    setErrors((e) => {
      const rest = { ...e }
      delete rest[key]
      return rest
    })
  }

  const current = STEPS[step]
  const last = step === STEPS.length - 1
  const planning = isPlanningIelts(form.ieltsStatus)

  function next() {
    const found = validateOnboardingStep(step, form)
    setErrors(found)
    const first = Object.keys(found)[0]
    if (first) {
      focusField(first)
      return
    }
    if (!last) setStep(step + 1)
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!last) return next()
    // Validate every step again, so nothing skipped by going back can be sent incomplete.
    for (let i = 0; i < STEPS.length; i += 1) {
      const found = validateOnboardingStep(i, form)
      if (Object.keys(found).length > 0) {
        setStep(i)
        setErrors(found)
        return
      }
    }
    setBusy(true)
    setFormError(null)
    try {
      const zone = Intl.DateTimeFormat().resolvedOptions().timeZone
      await completeOnboarding(toOnboardingBody(form, zone))
      await reloadUser()
      toast.success(editing ? 'Your learning plan was updated.' : 'Your learning plan is ready.')
      navigate('/app', { replace: true })
    } catch (error) {
      setFormError(describeAuthError(normalizeApiError(error)))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="onboarding">
      <p className="text-muted-sm mb-1" aria-live="polite">
        Step {step + 1} of {STEPS.length}
      </p>
      <div className="progress mb-4" role="progressbar" aria-label="Set-up progress" aria-valuemin={0} aria-valuemax={STEPS.length} aria-valuenow={step + 1}>
        <div className="progress-bar" style={{ width: `${((step + 1) / STEPS.length) * 100}%` }} />
      </div>
      <h1 className="h3" tabIndex={-1} ref={headingRef}>
        {editing ? 'Edit your learning plan' : 'Set up your learning plan'}: {current?.title}
      </h1>
      {formError && <Alert kind="danger" focusOnMount>{formError}</Alert>}

      <form onSubmit={submit} noValidate className="mt-3">
        {step === 0 && (
          <>
            <SelectField
              id="nativeLanguage"
              label="What is your first language?"
              value={form.nativeLanguage}
              onChange={(v) => set('nativeLanguage', v)}
              options={NATIVE_LANGUAGES.map((l) => ({ value: l, label: l }))}
              placeholder="Choose a language"
              error={errors.nativeLanguage}
              hint="It helps us explain things in a way that suits you."
              disabled={busy}
            />
            <ChoiceGroup
              name="level"
              legend="Which describes your English best today?"
              options={LEVELS}
              value={form.level}
              onChange={(v) => set('level', v)}
              error={errors.level}
              disabled={busy}
            />
          </>
        )}

        {step === 1 && (
          <>
            <ChoiceGroup
              name="ieltsStatus"
              legend="Where are you with IELTS?"
              options={IELTS_STATUSES}
              value={form.ieltsStatus}
              onChange={(v) => set('ieltsStatus', v)}
              error={errors.ieltsStatus}
              disabled={busy}
            />
            {planning && (
              <>
                <ChoiceGroup
                  name="ieltsModule"
                  legend="Which test?"
                  options={IELTS_MODULES}
                  value={form.ieltsModule}
                  onChange={(v) => set('ieltsModule', v)}
                  error={errors.ieltsModule}
                  disabled={busy}
                />
                <SelectField
                  id="targetBand"
                  label="Target band score"
                  value={form.targetBand}
                  onChange={(v) => set('targetBand', v)}
                  options={TARGET_BANDS.map((b) => ({ value: b, label: b }))}
                  placeholder="Choose a band"
                  error={errors.targetBand}
                  disabled={busy}
                />
                <div className="mb-3">
                  <label htmlFor="examDate" className="form-label fw-semibold">Exam date (optional)</label>
                  <input
                    id="examDate"
                    name="examDate"
                    type="date"
                    className={`form-control${errors.examDate ? ' is-invalid' : ''}`}
                    value={form.examDate}
                    onChange={(e) => set('examDate', e.target.value)}
                    disabled={busy}
                    aria-invalid={errors.examDate ? true : undefined}
                    aria-describedby={errors.examDate ? 'examDate-error' : undefined}
                  />
                  {errors.examDate && <div id="examDate-error" className="field-error">{errors.examDate}</div>}
                </div>
              </>
            )}
          </>
        )}

        {step === 2 && (
          <MultiChoiceGroup
            name="goals"
            legend="What do you want to work on? Choose all that apply."
            options={GOALS}
            values={form.goals}
            onToggle={(g) => set('goals', toggleGoal(form.goals, g))}
            error={errors.goals}
            disabled={busy}
          />
        )}

        {step === 3 && (
          <ChoiceGroup
            name="dailyMinutes"
            legend="How long can you study each day?"
            options={DAILY_MINUTES.map((m) => ({ value: m, label: MINUTE_LABELS[m] ?? `${m} minutes` }))}
            value={form.dailyMinutes}
            onChange={(v) => set('dailyMinutes', v)}
            error={errors.dailyMinutes}
            disabled={busy}
          />
        )}

        <div className="d-flex justify-content-between mt-4">
          <button type="button" className="btn btn-outline-secondary" onClick={() => setStep(step - 1)} disabled={step === 0 || busy}>
            Back
          </button>
          {last ? (
            <button type="submit" className="btn btn-primary" disabled={busy} aria-busy={busy}>
              {busy && <span className="spinner-border spinner-border-sm me-2" aria-hidden="true" />}
              {editing ? 'Save changes' : 'Finish'}
            </button>
          ) : (
            <button type="button" className="btn btn-primary" onClick={next} disabled={busy}>
              Next
            </button>
          )}
        </div>
      </form>
    </div>
  )
}
