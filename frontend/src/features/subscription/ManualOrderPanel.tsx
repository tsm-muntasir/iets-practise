import { useId, useState, type FormEvent } from 'react'

import { Alert } from '../../components/feedback'
import { Card } from '../../components/ui'
import { submitManualOrder, withdrawManualOrder } from '../../services/billingApi'
import type { ManualOrder } from '../../types/billing'
import { normaliseTransactionId } from '../../utils/billing'
import { normalizeApiError } from '../../utils/errors'
import { formatMoney } from '../../utils/plans'

export function ManualOrderPanel({
  order,
  instructions,
  onChanged,
}: {
  order: ManualOrder
  instructions: string | null
  onChanged: () => void
}) {
  const inputId = useId()
  const [txn, setTxn] = useState('')
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [fieldError, setFieldError] = useState<string | undefined>()

  async function send(event: FormEvent) {
    event.preventDefault()
    const cleaned = normaliseTransactionId(txn)
    if (cleaned === null) {
      setFieldError('Enter the transaction ID from your payment receipt. Use letters and numbers only, at least 4 characters.')
      return
    }
    setFieldError(undefined)
    setBusy(true)
    setProblem(null)
    try {
      await submitManualOrder(order.id, cleaned)
      onChanged()
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  async function withdraw() {
    setBusy(true)
    setProblem(null)
    try {
      await withdrawManualOrder(order.id)
      onChanged()
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Your pass order">
      {problem && <Alert kind="danger">{problem}</Alert>}
      <p className="mb-1">
        <span className="fw-semibold">{order.plan_name ?? 'Pass'}</span>
        {order.duration_days !== null && <> for {order.duration_days} days</>}:{' '}
        <span className="fw-semibold">{formatMoney(order.amount_minor, order.currency)}</span>
      </p>
      <p className="small text-muted-sm">
        Your reference is <strong>{order.reference}</strong>. Quote it if you contact us about this payment.
      </p>

      {order.status === 'pending' ? (
        <>
          {instructions && (
            <>
              <h3 className="h6">How to pay</h3>
              <p style={{ whiteSpace: 'pre-wrap' }}>{instructions}</p>
            </>
          )}
          <form onSubmit={send} noValidate>
            <div className="mb-3">
              <label htmlFor={inputId} className="form-label fw-semibold">
                Transaction ID from your payment receipt
              </label>
              <input
                id={inputId}
                className={`form-control${fieldError ? ' is-invalid' : ''}`}
                value={txn}
                onChange={(e) => setTxn(e.target.value)}
                autoComplete="off"
                aria-invalid={fieldError ? true : undefined}
                aria-describedby={fieldError ? `${inputId}-error` : undefined}
              />
              {fieldError && (
                <div id={`${inputId}-error`} className="invalid-feedback d-block">
                  {fieldError}
                </div>
              )}
            </div>
            <div className="d-flex flex-wrap gap-2">
              <button type="submit" className="btn btn-primary" disabled={busy}>
                Send for review
              </button>
              <button type="button" className="btn btn-outline-secondary" onClick={withdraw} disabled={busy}>
                Withdraw this order
              </button>
            </div>
          </form>
        </>
      ) : (
        <Alert kind="info">
          We have your transaction ID ({order.transaction_id}). A person checks each payment, so your plan will not change until it is
          approved. You do not need to do anything else.
        </Alert>
      )}
    </Card>
  )
}
