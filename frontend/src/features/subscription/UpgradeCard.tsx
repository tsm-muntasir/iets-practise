import { useState } from 'react'
import { Link } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { Card } from '../../components/ui'
import { createManualOrder, startCheckout } from '../../services/billingApi'
import type { Plan } from '../../types/api'
import type { CurrentSubscription } from '../../types/billing'
import { cardOffers, passOffers, type Offer } from '../../utils/billing'
import { normalizeApiError } from '../../utils/errors'
import { goToPaymentPage } from '../../utils/navigation'
import { describePrice } from '../../utils/plans'

export function UpgradeCard({ plans, billing, onChanged }: { plans: Plan[]; billing: CurrentSubscription; onChanged: () => void }) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  if (!billing.payments_enabled) {
    return (
      <Card title="Upgrades">
        <p className="mb-0">
          Paid plans are not open yet, so there is nothing to buy right now. You will see prices on the{' '}
          <Link to="/pricing">plans page</Link> before they open.
        </p>
      </Card>
    )
  }

  const sub = billing.subscription
  const cards = billing.card_payments_available ? cardOffers(plans) : []
  const passes = billing.manual_payments_available && !billing.open_manual_order ? passOffers(plans) : []
  const subscribed = sub !== null
  // A pass can be topped up with the same plan. A different plan, or a card subscription, blocks buying one.
  const passBlocked = sub?.kind === 'recurring'
  const allowedPasses = sub?.kind === 'prepaid_pass' ? passes.filter((o) => o.plan.code === sub.plan_code) : passes

  async function subscribe(offer: Offer) {
    if (offer.price.interval === null) return
    setBusy(true)
    setProblem(null)
    try {
      const url = await startCheckout(offer.plan.code, offer.price.interval)
      if (!goToPaymentPage(url)) setProblem('We could not open the payment page. Please try again later.')
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  async function order(offer: Offer) {
    if (offer.price.duration_days === null) return
    setBusy(true)
    setProblem(null)
    try {
      await createManualOrder(offer.plan.code, offer.price.duration_days)
      onChanged()
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  const nothingToOffer = cards.length === 0 && passes.length === 0 && !billing.open_manual_order
  return (
    <Card title="Upgrades">
      {problem && <Alert kind="danger">{problem}</Alert>}
      {nothingToOffer && (
        <p className="mb-0">
          Payments are switched on, but no way to pay is ready yet. Please check back soon, or{' '}
          <Link to="/contact">contact us</Link>.
        </p>
      )}

      {cards.length > 0 && (
        <section aria-labelledby="card-heading" className="mb-3">
          <h3 id="card-heading" className="h6">
            Pay by card (renews automatically)
          </h3>
          {subscribed && <p className="small text-muted-sm">You already have a plan. Manage or cancel it above before choosing another.</p>}
          <ul className="list-unstyled mb-0">
            {cards.map((offer) => {
              const label = `${offer.plan.name}, ${describePrice(offer.price)}`
              return (
                <li key={`${offer.plan.code}-${offer.price.interval}`} className="d-flex flex-wrap justify-content-between align-items-center gap-2 py-2">
                  <span>{label}</span>
                  <button
                    type="button"
                    className="btn btn-primary"
                    aria-label={`Subscribe to ${label}`}
                    disabled={busy || subscribed}
                    onClick={() => subscribe(offer)}
                  >
                    Subscribe
                  </button>
                </li>
              )
            })}
          </ul>
        </section>
      )}

      {passes.length > 0 && (
        <section aria-labelledby="pass-heading">
          <h3 id="pass-heading" className="h6">
            Prepaid pass (no renewal)
          </h3>
          <p className="small text-muted-sm">
            You pay outside this site and send us the transaction ID. A person checks it before your plan changes.
          </p>
          {passBlocked && <p className="small text-muted-sm">You have a card subscription, so a pass is not available.</p>}
          {sub?.kind === 'prepaid_pass' && allowedPasses.length === 0 && (
            <p className="small text-muted-sm">You can add days to your current plan once more passes are available.</p>
          )}
          <ul className="list-unstyled mb-0">
            {(passBlocked ? [] : allowedPasses).map((offer) => {
              const label = `${offer.plan.name}, ${describePrice(offer.price)}`
              return (
                <li key={`${offer.plan.code}-${offer.price.duration_days}`} className="d-flex flex-wrap justify-content-between align-items-center gap-2 py-2">
                  <span>{label}</span>
                  <button
                    type="button"
                    className="btn btn-outline-primary"
                    aria-label={`Order ${label}`}
                    disabled={busy}
                    onClick={() => order(offer)}
                  >
                    Order pass
                  </button>
                </li>
              )
            })}
          </ul>
        </section>
      )}
    </Card>
  )
}
