import { describe, expect, it } from 'vitest'

import type { Entitlements, Plan, PlanPrice } from '../types/api'
import { describePrice, featureLines, formatMoney, priceLines } from './plans'

const free: Entitlements = {
  speaking_minutes_per_day: 10, mock_tests_per_month: 1, report_detail: 'basic', grammar_vocab_analysis: 'basic',
  pronunciation_lab: false, analytics_level: 'basic', study_plan: false, priority_processing: false, history_days: 7,
  vocabulary_notebook_limit: 100, ai_text_requests_per_day: 30, max_concurrent_sessions: 1, monthly_cost_ceiling_usd: null,
}
const premium: Entitlements = {
  ...free, speaking_minutes_per_day: 120, mock_tests_per_month: 20, report_detail: 'detailed', grammar_vocab_analysis: 'full',
  pronunciation_lab: true, analytics_level: 'advanced', study_plan: true, priority_processing: true, history_days: null,
}

describe('formatMoney', () => {
  it('converts minor units using the currency exponent', () => {
    expect(formatMoney(1234, 'USD')).toBe('$12.34')
    expect(formatMoney(500, 'JPY')).toBe('¥500') // JPY has no minor unit
  })
})

describe('describePrice', () => {
  const recurring: PlanPrice = { provider: 'stripe', kind: 'recurring', interval: 'month', duration_days: null, currency: 'USD', amount_minor: 1234 }
  it('describes recurring and prepaid prices', () => {
    expect(describePrice(recurring)).toBe('$12.34 per month')
    expect(describePrice({ ...recurring, interval: 'year' })).toBe('$12.34 per year')
    expect(describePrice({ ...recurring, kind: 'prepaid_pass', interval: null, duration_days: 30 })).toBe('$12.34 for 30 days')
  })

  it('lists nothing when the plan has no prices, so no price is ever invented', () => {
    const plan: Plan = { code: 'pro', name: 'Pro', entitlements: free, prices: [] }
    expect(priceLines(plan)).toEqual([])
  })
})

describe('featureLines', () => {
  it('reflects the limits, with correct singular and plural wording', () => {
    const lines = featureLines(free)
    expect(lines[0]).toBe('10 minutes of AI speaking practice per day')
    expect(lines[1]).toBe('1 full IELTS mock test per month')
    expect(lines).toContain('Basic speaking feedback')
    expect(lines).toContain('Practice history for 7 days')
    expect(lines.includes('Pronunciation Lab')).toBe(false)
  })

  it('shows hours for round hour limits and the premium extras', () => {
    const lines = featureLines(premium)
    expect(lines[0]).toBe('2 hours of AI speaking practice per day')
    expect(lines[1]).toBe('20 full IELTS mock tests per month')
    for (const expected of ['Pronunciation Lab', 'Advanced learning analytics', 'Personalised study plan', 'Priority processing', 'Full practice history']) {
      expect(lines).toContain(expected)
    }
  })

  it('never claims unlimited AI usage', () => {
    for (const e of [free, premium]) {
      expect(featureLines(e).join(' ').toLowerCase().includes('unlimited')).toBe(false)
    }
  })
})
