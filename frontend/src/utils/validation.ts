/**
 * Client-side form validation. This is a convenience for fast feedback. The server enforces
 * the same rules and is authoritative (see backend/app/core/password_policy.py).
 */

export const PASSWORD_MIN_LENGTH = 10
export const PASSWORD_MAX_LENGTH = 128

export type FieldErrors<K extends string> = Partial<Record<K, string>>

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/

export function validateEmail(value: string): string | undefined {
  const email = value.trim()
  if (!email) return 'Enter your email address.'
  if (email.length > 254 || !EMAIL_PATTERN.test(email)) return 'Enter a valid email address.'
  return undefined
}

export function validateNewPassword(
  password: string,
  context: { email?: string; fullName?: string } = {},
): string | undefined {
  if (!password) return 'Choose a password.'
  if (password.length < PASSWORD_MIN_LENGTH) return `Use at least ${PASSWORD_MIN_LENGTH} characters.`
  if (password.length > PASSWORD_MAX_LENGTH) return `Use at most ${PASSWORD_MAX_LENGTH} characters.`
  if (new Set(password.toLowerCase()).size <= 2) return 'This password is too easy to guess.'
  const lowered = password.toLowerCase()
  const local = context.email?.split('@')[0]?.toLowerCase() ?? ''
  if (local.length >= 4 && lowered.includes(local)) return 'Do not include your email address in your password.'
  for (const part of (context.fullName ?? '').toLowerCase().split(/\s+/)) {
    if (part.length >= 4 && lowered.includes(part)) return 'Do not include your name in your password.'
  }
  return undefined
}

export interface RegisterForm {
  fullName: string
  email: string
  password: string
  confirmPassword: string
  acceptTerms: boolean
  confirmAge: boolean
}

export type RegisterField = keyof RegisterForm

/** The two consents every new account needs, whether it is created with a password or with Google. */
export function validateConsent(form: Pick<RegisterForm, 'acceptTerms' | 'confirmAge'>): FieldErrors<'acceptTerms' | 'confirmAge'> {
  const errors: FieldErrors<'acceptTerms' | 'confirmAge'> = {}
  if (!form.acceptTerms) errors.acceptTerms = 'Accept the Terms and Privacy Policy to continue.'
  if (!form.confirmAge) errors.confirmAge = 'You must be 16 or older to create an account.'
  return errors
}

export function validateRegister(form: RegisterForm): FieldErrors<RegisterField> {
  const errors: FieldErrors<RegisterField> = {}
  if (!form.fullName.trim()) errors.fullName = 'Enter your name.'
  const emailError = validateEmail(form.email)
  if (emailError) errors.email = emailError
  const passwordError = validateNewPassword(form.password, { email: form.email, fullName: form.fullName })
  if (passwordError) errors.password = passwordError
  if (!errors.password && form.confirmPassword !== form.password) errors.confirmPassword = 'The passwords do not match.'
  return { ...errors, ...validateConsent(form) }
}

export interface LoginForm {
  email: string
  password: string
}

export type LoginField = keyof LoginForm

export function validateLogin(form: LoginForm): FieldErrors<LoginField> {
  const errors: FieldErrors<LoginField> = {}
  const emailError = validateEmail(form.email)
  if (emailError) errors.email = emailError
  if (!form.password) errors.password = 'Enter your password.'
  return errors
}

export interface ResetForm {
  password: string
  confirmPassword: string
}

export type ResetField = keyof ResetForm

export function validateReset(form: ResetForm): FieldErrors<ResetField> {
  const errors: FieldErrors<ResetField> = {}
  const passwordError = validateNewPassword(form.password)
  if (passwordError) errors.password = passwordError
  if (!errors.password && form.confirmPassword !== form.password) errors.confirmPassword = 'The passwords do not match.'
  return errors
}

export function hasErrors(errors: object): boolean {
  return Object.keys(errors).length > 0
}

export interface ChangePasswordForm {
  currentPassword: string
  newPassword: string
  confirmPassword: string
}

export type ChangePasswordField = keyof ChangePasswordForm

export function validateChangePassword(
  form: ChangePasswordForm,
  context: { email?: string; fullName?: string } = {},
): FieldErrors<ChangePasswordField> {
  const errors: FieldErrors<ChangePasswordField> = {}
  if (!form.currentPassword) errors.currentPassword = 'Enter your current password.'
  const problem = validateNewPassword(form.newPassword, context)
  if (problem) errors.newPassword = problem
  else if (form.newPassword === form.currentPassword) errors.newPassword = 'Choose a password you are not using now.'
  if (!errors.newPassword && form.confirmPassword !== form.newPassword) errors.confirmPassword = 'The passwords do not match.'
  return errors
}

export interface ContactForm {
  name: string
  email: string
  message: string
}

export type ContactField = keyof ContactForm

export const CONTACT_MESSAGE_MIN = 10
export const CONTACT_MESSAGE_MAX = 2000

export function validateContact(form: ContactForm): FieldErrors<ContactField> {
  const errors: FieldErrors<ContactField> = {}
  if (!form.name.trim()) errors.name = 'Enter your name.'
  else if (form.name.trim().length > 100) errors.name = 'Use 100 characters or fewer.'
  const emailError = validateEmail(form.email)
  if (emailError) errors.email = emailError
  const message = form.message.trim()
  if (message.length < CONTACT_MESSAGE_MIN) errors.message = `Write at least ${CONTACT_MESSAGE_MIN} characters.`
  else if (message.length > CONTACT_MESSAGE_MAX) errors.message = `Use ${CONTACT_MESSAGE_MAX} characters or fewer.`
  return errors
}
