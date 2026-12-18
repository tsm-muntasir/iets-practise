import type { Plan, PlanPrice } from '../types/api'
import type { PaymentStatus, SubscriptionInfo } from '../types/billing'

export function formatDate(iso: string | null, locale = 'en'): string {
  if (!iso) return 'an unknown date'
  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium' }).format(new Date(iso))
}

export interface SubscriptionSummary {
  headline: string
  detail: string
  tone: 'ok' | 'warning' | 'neutral'
}

/** One plain-language description of where a subscription stands. Never says "active" when access is off. */
export function describeSubscription(sub: SubscriptionInfo, locale = 'en'): SubscriptionSummary {
  const end = formatDate(sub.current_period_end, locale)
  if (sub.kind === 'prepaid_pass') {
    return sub.grants_access
      ? { headline: `${sub.plan_name} prepaid pass`, detail: `Your pass ends on ${end}. Buy another before then to add more days.`, tone: 'ok' }
      : { headline: `${sub.plan_name} prepaid pass`, detail: `Your pass ended on ${end}.`, tone: 'neutral' }
  }
  if (sub.status === 'past_due') {
    return sub.grants_access
      ? {
          headline: `${sub.plan_name}: payment needed`,
          detail: `Your last payment did not go through. Your plan stays on until ${formatDate(sub.grace_until, locale)}. Update your card to keep it.`,
          tone: 'warning',
        }
      : {
          headline: `${sub.plan_name}: payment needed`,
          detail: 'Your last payment did not go through and your plan is paused. Update your card to turn it back on.',
          tone: 'warning',
        }
  }
  if (!sub.grants_access) {
    return {
      headline: sub.plan_name,
      detail: 'We are waiting for your latest payment to be confirmed. Your plan is paused until it is.',
      tone: 'warning',
    }
  }
  if (sub.cancel_at_period_end) {
    return { headline: sub.plan_name, detail: `Ends on ${end}. You will not be charged again.`, tone: 'neutral' }
  }
  return { headline: sub.plan_name, detail: `Renews on ${end}.`, tone: 'ok' }
}

const PAYMENT_LABELS: Record<PaymentStatus, string> = {
  succeeded: 'Paid',
  failed: 'Failed',
  refunded: 'Refunded',
  pending: 'Waiting for your transaction ID',
  pending_review: 'Waiting for review',
  rejected: 'Not accepted',
}

export function paymentStatusLabel(status: PaymentStatus): string {
  return PAYMENT_LABELS[status]
}

export interface Offer {
  plan: Plan
  price: PlanPrice
}

function offers(plans: Plan[], match: (p: PlanPrice) => boolean): Offer[] {
  return plans
    .filter((plan) => plan.code !== 'free')
    .flatMap((plan) => plan.prices.filter(match).map((price) => ({ plan, price })))
}

/** Recurring card prices the learner can subscribe to. */
export function cardOffers(plans: Plan[]): Offer[] {
  return offers(plans, (p) => p.provider === 'stripe' && p.kind === 'recurring' && p.interval !== null)
}

/** Prepaid passes paid outside the app and approved by our team. */
export function passOffers(plans: Plan[]): Offer[] {
  return offers(plans, (p) => p.provider === 'manual' && p.kind === 'prepaid_pass' && p.duration_days !== null)
}

const TRANSACTION_ID = /^[A-Z0-9._-]{4,60}$/

/** Mirrors the server's rule so a typo is caught before the request. The server still decides. */
export function normaliseTransactionId(raw: string): string | null {
  const cleaned = raw.trim().toUpperCase()
  return TRANSACTION_ID.test(cleaned) ? cleaned : null
}
