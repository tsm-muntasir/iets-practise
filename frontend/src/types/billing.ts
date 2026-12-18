export type SubscriptionStatus = 'active' | 'trialing' | 'past_due' | 'canceled' | 'expired' | 'incomplete'
export type PaymentStatus = 'pending' | 'pending_review' | 'succeeded' | 'failed' | 'refunded' | 'rejected'

export interface SubscriptionInfo {
  status: SubscriptionStatus
  provider: string
  kind: 'recurring' | 'prepaid_pass'
  plan_code: string
  plan_name: string
  current_period_end: string | null
  cancel_at_period_end: boolean
  grace_until: string | null
  /** False when the period or grace period is over but the record has not been closed yet. */
  grants_access: boolean
}

export interface ManualOrder {
  id: string
  status: 'pending' | 'pending_review'
  plan_code: string | null
  plan_name: string | null
  duration_days: number | null
  amount_minor: number
  currency: string
  reference: string
  transaction_id: string | null
  created_at: string
}

export interface CurrentSubscription {
  payments_enabled: boolean
  card_payments_available: boolean
  manual_payments_available: boolean
  subscription: SubscriptionInfo | null
  open_manual_order: ManualOrder | null
  manual_payment_instructions: string | null
}

export interface PaymentRow {
  id: string
  provider: string
  status: PaymentStatus
  amount_minor: number
  currency: string
  plan_code: string | null
  created_at: string
  paid_at: string | null
  invoice_url: string | null
  reference: string | null
  transaction_id: string | null
  failure_reason: string | null
  review_note: string | null
}
