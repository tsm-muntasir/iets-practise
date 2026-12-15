import { useState, type FormEvent } from 'react'

import { Alert, SubmitButton } from '../../components/feedback'
import { TextField } from '../../components/FormField'
import { CONTACT_INTRO } from '../../content/marketing'
import { useFocusFirstError } from '../../hooks/useFocusFirstError'
import { sendContact } from '../../services/publicApi'
import { normalizeApiError } from '../../utils/errors'
import {
  CONTACT_MESSAGE_MAX,
  hasErrors,
  validateContact,
  type ContactField,
} from '../../utils/validation'
import { PageIntro } from './parts'

const ORDER: readonly ContactField[] = ['name', 'email', 'message']

export function ContactPage() {
  const focusFirstError = useFocusFirstError()
  const [form, setForm] = useState({ name: '', email: '', message: '' })
  // Real visitors never see or fill this field. Simple bots do.
  const [trap, setTrap] = useState('')
  const [errors, setErrors] = useState<Partial<Record<ContactField, string>>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    const found = validateContact(form)
    setErrors(found)
    if (hasErrors(found)) {
      focusFirstError(found, ORDER)
      return
    }
    setBusy(true)
    try {
      await sendContact({ name: form.name.trim(), email: form.email.trim(), message: form.message.trim(), website: trap })
      setSent(true)
    } catch (error) {
      const apiError = normalizeApiError(error)
      setFormError(
        apiError.code === 'contact_unavailable'
          ? 'The contact form is not available right now. Please try again later.'
          : apiError.code === 'rate_limited'
            ? 'You have sent several messages recently. Please try again later.'
            : apiError.message,
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageIntro title="Contact us">{CONTACT_INTRO}</PageIntro>
      <section className="container pb-5">
        <div className="col-lg-6 px-0">
          {sent ? (
            <Alert kind="success">Thanks. Your message has been sent, and we will reply by email.</Alert>
          ) : (
            <form onSubmit={onSubmit} noValidate>
              {formError && (
                <Alert kind="danger" focusOnMount>
                  {formError}
                </Alert>
              )}
              <TextField id="name" label="Your name" autoComplete="name" value={form.name} onChange={(name) => setForm((f) => ({ ...f, name }))} error={errors.name} disabled={busy} />
              <TextField id="email" label="Email" type="email" autoComplete="email" value={form.email} onChange={(email) => setForm((f) => ({ ...f, email }))} error={errors.email} disabled={busy} />
              <div className="mb-3">
                <label htmlFor="message" className="form-label fw-semibold">Message</label>
                <textarea
                  id="message"
                  name="message"
                  rows={6}
                  className={`form-control${errors.message ? ' is-invalid' : ''}`}
                  value={form.message}
                  onChange={(e) => setForm((f) => ({ ...f, message: e.target.value }))}
                  disabled={busy}
                  aria-invalid={errors.message ? true : undefined}
                  aria-describedby={errors.message ? 'message-error message-count' : 'message-count'}
                />
                <div id="message-count" className="form-text">
                  {form.message.trim().length} of {CONTACT_MESSAGE_MAX} characters
                </div>
                {errors.message && <div id="message-error" className="field-error">{errors.message}</div>}
              </div>
              <div className="visually-hidden" aria-hidden="true">
                <label htmlFor="website">Leave this field empty</label>
                <input id="website" name="website" type="text" tabIndex={-1} autoComplete="off" value={trap} onChange={(e) => setTrap(e.target.value)} />
              </div>
              <SubmitButton busy={busy}>Send message</SubmitButton>
            </form>
          )}
        </div>
      </section>
    </>
  )
}
