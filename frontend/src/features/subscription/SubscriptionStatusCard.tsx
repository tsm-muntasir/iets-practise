import { useState } from 'react'

import { Alert } from '../../components/feedback'
import { Card, ConfirmDialog } from '../../components/ui'
import { cancelSubscription, openBillingPortal } from '../../services/billingApi'
import type { SubscriptionInfo } from '../../types/billing'
import { describeSubscription } from '../../utils/billing'
import { normalizeApiError } from '../../utils/errors'
import { goToPaymentPage } from '../../utils/navigation'

export function SubscriptionStatusCard({ sub, onChanged }: { sub: SubscriptionInfo; onChanged: () => void }) {
  const [busy, setBusy] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const summary = describeSubscription(sub)
  const recurring = sub.kind === 'recurring'

  async function manage() {
    setBusy(true)
    setProblem(null)
    try {
      const url = await openBillingPortal()
      if (!goToPaymentPage(url)) setProblem('We could not open the billing page. Please try again later.')
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  async function cancel() {
    setBusy(true)
    setProblem(null)
    try {
      await cancelSubscription()
      setConfirming(false)
      onChanged()
    } catch (e) {
      setConfirming(false)
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Your subscription">
      {problem && <Alert kind="danger">{problem}</Alert>}
      <p className="h5 mb-1">{summary.headline}</p>
      <p className={summary.tone === 'warning' ? 'text-warning-emphasis mb-3' : 'mb-3'}>{summary.detail}</p>
      {recurring && (
        <div className="d-flex flex-wrap gap-2">
          <button type="button" className="btn btn-outline-primary" onClick={manage} disabled={busy}>
            Update card or view invoices
          </button>
          {!sub.cancel_at_period_end && (
            <button type="button" className="btn btn-outline-danger" onClick={() => setConfirming(true)} disabled={busy}>
              Cancel subscription
            </button>
          )}
        </div>
      )}
      <ConfirmDialog
        open={confirming}
        title="Cancel your subscription?"
        confirmLabel="Yes, cancel at the end of the period"
        cancelLabel="Keep my subscription"
        danger
        busy={busy}
        onConfirm={cancel}
        onCancel={() => setConfirming(false)}
      >
        <p className="mb-0">
          You keep your plan until the end of the period you have paid for. After that you move to the Free plan, and you will not be
          charged again.
        </p>
      </ConfirmDialog>
    </Card>
  )
}
