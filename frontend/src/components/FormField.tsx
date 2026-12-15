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

interface SelectFieldProps extends FieldBase {
  value: string
  onChange: (value: string) => void
  options: ReadonlyArray<{ value: string; label: string }>
  placeholder?: string
  disabled?: boolean
}

export function SelectField({ id, label, error, hint, value, onChange, options, placeholder, disabled }: SelectFieldProps) {
  const describedBy = [error ? `${id}-error` : null, hint ? `${id}-hint` : null].filter(Boolean).join(' ') || undefined
  return (
    <div className="mb-3">
      <label htmlFor={id} className="form-label fw-semibold">
        {label}
      </label>
      <select
        id={id}
        name={id}
        className={`form-select${error ? ' is-invalid' : ''}`}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
      >
        {placeholder !== undefined && <option value="">{placeholder}</option>}
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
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

interface ChoiceOption<V extends string | number> {
  value: V
  label: string
  hint?: string
}

interface ChoiceGroupProps<V extends string | number> {
  name: string
  legend: ReactNode
  options: ReadonlyArray<ChoiceOption<V>>
  value: V | '' | 0
  onChange: (value: V) => void
  error?: string | undefined
  disabled?: boolean
}

/** A radio group presented as selectable cards. A real fieldset and legend, so assistive technology announces it. */
export function ChoiceGroup<V extends string | number>({ name, legend, options, value, onChange, error, disabled }: ChoiceGroupProps<V>) {
  return (
    <fieldset className="mb-3" aria-describedby={error ? `${name}-error` : undefined}>
      <legend className="form-label fw-semibold fs-6">{legend}</legend>
      <div className="choice-grid">
        {options.map((o) => {
          const id = `${name}-${String(o.value)}`
          return (
            <div key={String(o.value)} className="choice">
              <input
                id={id}
                type="radio"
                className="choice-input"
                name={name}
                value={String(o.value)}
                checked={value === o.value}
                onChange={() => onChange(o.value)}
                disabled={disabled}
              />
              <label htmlFor={id} className="choice-label">
                <span className="fw-semibold">{o.label}</span>
                {o.hint && <span className="d-block text-muted-sm small">{o.hint}</span>}
              </label>
            </div>
          )
        })}
      </div>
      {error && (
        <div id={`${name}-error`} className="field-error">
          {error}
        </div>
      )}
    </fieldset>
  )
}

interface MultiChoiceProps<V extends string> {
  name: string
  legend: ReactNode
  options: ReadonlyArray<ChoiceOption<V>>
  values: ReadonlyArray<V>
  onToggle: (value: V) => void
  error?: string | undefined
  disabled?: boolean
}

export function MultiChoiceGroup<V extends string>({ name, legend, options, values, onToggle, error, disabled }: MultiChoiceProps<V>) {
  return (
    <fieldset className="mb-3" aria-describedby={error ? `${name}-error` : undefined}>
      <legend className="form-label fw-semibold fs-6">{legend}</legend>
      <div className="choice-grid">
        {options.map((o) => {
          const id = `${name}-${o.value}`
          return (
            <div key={o.value} className="choice">
              <input
                id={id}
                type="checkbox"
                className="choice-input"
                name={name}
                checked={values.includes(o.value)}
                onChange={() => onToggle(o.value)}
                disabled={disabled}
              />
              <label htmlFor={id} className="choice-label">
                <span className="fw-semibold">{o.label}</span>
              </label>
            </div>
          )
        })}
      </div>
      {error && (
        <div id={`${name}-error`} className="field-error">
          {error}
        </div>
      )}
    </fieldset>
  )
}
