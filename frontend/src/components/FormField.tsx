import type { ReactNode } from 'react'

interface FieldBase {
  id: string
  label: ReactNode
  error?: string | undefined
  hint?: string | undefined
}

interface TextFieldProps extends FieldBase {
  type?: 'text' | 'email' | 'password'
  value: string
  onChange: (value: string) => void
  autoComplete?: string
  disabled?: boolean
  required?: boolean
}

/** Accessible text input: real <label>, error and hint wired up with aria-describedby. */
export function TextField({
  id,
  label,
  error,
  hint,
  type = 'text',
  value,
  onChange,
  autoComplete,
  disabled,
  required,
}: TextFieldProps) {
  const describedBy = [error ? `${id}-error` : null, hint ? `${id}-hint` : null].filter(Boolean).join(' ') || undefined
  return (
    <div className="mb-3">
      <label htmlFor={id} className="form-label fw-semibold">
        {label}
      </label>
      <input
        id={id}
        name={id}
        type={type}
        className={`form-control${error ? ' is-invalid' : ''}`}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        autoComplete={autoComplete}
        disabled={disabled}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
      />
      {hint && (
        <div id={`${id}-hint`} className="form-text">
          {hint}
        </div>
      )}
      {error && (
        <div id={`${id}-error`} className="field-error">
          {error}
        </div>
      )}
    </div>
  )
}

interface CheckboxFieldProps extends FieldBase {
  checked: boolean
  onChange: (checked: boolean) => void
  disabled?: boolean
}

export function CheckboxField({ id, label, error, checked, onChange, disabled }: CheckboxFieldProps) {
  return (
    <div className="mb-3">
      <div className="form-check">
        <input
          id={id}
          name={id}
          type="checkbox"
          className={`form-check-input${error ? ' is-invalid' : ''}`}
          checked={checked}
          onChange={(e) => onChange(e.target.checked)}
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : undefined}
        />
        <label htmlFor={id} className="form-check-label">
          {label}
        </label>
      </div>
      {error && (
        <div id={`${id}-error`} className="field-error">
          {error}
        </div>
      )}
    </div>
  )
}
