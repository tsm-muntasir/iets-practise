import { useEffect, useRef, type ReactNode } from 'react'

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="d-flex align-items-center justify-content-center gap-2 text-muted-sm" role="status">
      <span className="spinner-border spinner-border-sm" aria-hidden="true" />
      <span>{label}…</span>
    </div>
  )
}

export function FullPageSpinner() {
  return (
    <div className="page-centered">
      <Spinner />
    </div>
  )
}

interface AlertProps {
  kind: 'danger' | 'success' | 'warning' | 'info'
  children: ReactNode
  /** Move keyboard focus to the alert when it appears (used for form submit errors). */
  focusOnMount?: boolean
}

export function Alert({ kind, children, focusOnMount }: AlertProps) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (focusOnMount) ref.current?.focus()
  }, [focusOnMount])
  return (
    <div ref={ref} className={`alert alert-${kind}`} role={kind === 'danger' ? 'alert' : 'status'} tabIndex={-1}>
      {children}
    </div>
  )
}

export function SubmitButton({ busy, children }: { busy: boolean; children: ReactNode }) {
  return (
    <button type="submit" className="btn btn-primary w-100" disabled={busy} aria-busy={busy}>
      {busy && <span className="spinner-border spinner-border-sm me-2" aria-hidden="true" />}
      {children}
    </button>
  )
}
