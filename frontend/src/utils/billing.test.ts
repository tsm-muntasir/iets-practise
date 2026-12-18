import assert from 'node:assert/strict'
import { describe, it } from 'node:test'

import type { Plan, PlanPrice } from '../types/api'
import type { SubscriptionInfo } from '../types/billing'
import { cardOffers, describeSubscription, normaliseTransactionId, passOffers, paymentStatusLabel } from './billing'
import { isSafePaymentUrl } from './navigation'

const base: SubscriptionInfo = {
  status: 'active',
  provider: 'stripe',
  kind: 'recurring',
  plan_code: 'pro',
  plan_name: 'Pro',
  current_period_end: '2099-03-05T12:00:00Z',
  cancel_at_period_end: false,
  grace_until: null,
  grants_access: true,
}

describe('describeSubscription', () => {
  it('says when a card subscription renews', () => {
    const s = describeSubscription(base, 'en-GB')
    assert.equal(s.tone, 'ok')
    assert.match(s.detail, /^Renews on .*2099/)
  })

  it('says a canceled subscription ends and will not charge again', () => {
    const s = describeSubscription({ ...base, cancel_at_period_end: true }, 'en-GB')
    assert.match(s.detail, /^Ends on .*2099\. You will not be charged again\.$/)
    assert.equal(s.tone, 'neutral')
  })

  it('warns during the grace period and says the plan stays on', () => {
    const s = describeSubscription({ ...base, status: 'past_due', grace_until: '2099-03-01T12:00:00Z' }, 'en-GB')
    assert.equal(s.tone, 'warning')
    assert.match(s.detail, /stays on until .*2099/)
  })

  it('says the plan is paused once the grace period has passed', () => {
    const s = describeSubscription({ ...base, status: 'past_due', grants_access: false }, 'en-GB')
    assert.match(s.detail, /paused/)
  })

  it('never calls a subscription current when it no longer grants access', () => {
    const s = describeSubscription({ ...base, grants_access: false }, 'en-GB')
    assert.equal(s.tone, 'warning')
    assert.doesNotMatch(s.detail, /Renews/)
  })

  it('describes a prepaid pass, running or ended', () => {
    const pass = { ...base, kind: 'prepaid_pass' as const, provider: 'manual' }
    assert.match(describeSubscription(pass, 'en-GB').detail, /Your pass ends on/)
    assert.match(describeSubscription({ ...pass, grants_access: false }, 'en-GB').detail, /Your pass ended on/)
  })
})

describe('offers', () => {
  const price = (over: Partial<PlanPrice>): PlanPrice => ({
    provider: 'stripe',
    kind: 'recurring',
    interval: 'month',
    duration_days: null,
    currency: 'USD',
    amount_minor: 1000,
    ...over,
  })
  const plan = (code: string, prices: PlanPrice[]): Plan => ({ code, name: code, entitlements: {} as Plan['entitlements'], prices })
  const plans = [
    plan('free', [price({ amount_minor: 0 })]),
    plan('pro', [price({}), price({ provider: 'manual', kind: 'prepaid_pass', interval: null, duration_days: 30, currency: 'BDT' })]),
    plan('premium', []),
  ]

  it('lists card prices and passes separately, and never offers the free plan', () => {
    assert.deepEqual(cardOffers(plans).map((o) => o.plan.code), ['pro'])
    assert.deepEqual(passOffers(plans).map((o) => [o.plan.code, o.price.duration_days]), [['pro', 30]])
  })

  it('offers nothing for a plan with no price', () => {
    assert.equal(cardOffers([plan('premium', [])]).length, 0)
  })
})

describe('transaction ids', () => {
  it('trims and upper-cases a valid id', () => {
    assert.equal(normaliseTransactionId('  8n7a-6d5ee7m '), '8N7A-6D5EE7M')
  })
  it('refuses ids that are too short, too long or contain odd characters', () => {
    for (const bad of ['', 'abc', 'has space', 'semi;colon', '<b>', 'x'.repeat(61)]) assert.equal(normaliseTransactionId(bad), null)
  })
})

describe('payment labels and redirects', () => {
  it('has a plain label for each status', () => {
    assert.equal(paymentStatusLabel('succeeded'), 'Paid')
    assert.equal(paymentStatusLabel('pending_review'), 'Waiting for review')
    assert.equal(paymentStatusLabel('rejected'), 'Not accepted')
  })
  it('follows only https addresses to the payment page', () => {
    assert.equal(isSafePaymentUrl('https://checkout.stripe.com/c/pay/x'), true)
    for (const bad of ['http://checkout.test', 'javascript:alert(1)', '//evil.test', 'not a url', '']) assert.equal(isSafePaymentUrl(bad), false)
  })
})
