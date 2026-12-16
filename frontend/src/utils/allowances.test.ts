import { describe, expect, it } from 'vitest'

import type { Allowance } from '../types/api'
import { describeAllowance } from './allowances'

const NOW = new Date('2026-12-15T10:00:00Z')
const make = (over: Partial<Allowance>): Allowance => ({
  feature: 'speaking_seconds', unit: 'seconds', limit: 600, used: 0, remaining: 600, resets_at: '2026-12-16T00:00:00Z', warning: null, ...over,
})

describe('describeAllowance', () => {
  it('shows speaking time in minutes', () => {
    const v = describeAllowance(make({ used: 360, remaining: 240 }), NOW)
    expect(v.title).toBe('AI speaking practice today')
    expect(v.usage).toBe('6 of 10 minutes used')
    expect(v.remaining).toBe('4 minutes left')
    expect(v.percentUsed).toBe(60)
    expect(v.tone).toBe('ok')
  })

  it('handles the last minute and an empty allowance without odd wording', () => {
    expect(describeAllowance(make({ used: 560, remaining: 40, warning: 'near_limit' }), NOW).remaining).toBe('less than a minute left')
    expect(describeAllowance(make({ used: 540, remaining: 60 }), NOW).remaining).toBe('1 minute left')
    const full = describeAllowance(make({ used: 600, remaining: 0, warning: 'exhausted' }), NOW)
    expect(full.remaining).toBe('None left')
    expect(full.tone).toBe('full')
    expect(full.percentUsed).toBe(100)
  })

  it('maps the server warning to a tone', () => {
    expect(describeAllowance(make({ warning: 'near_limit' }), NOW).tone).toBe('warn')
    expect(describeAllowance(make({ warning: null }), NOW).tone).toBe('ok')
  })

  it('counts mock tests with correct singular and plural wording', () => {
    const one = describeAllowance(make({ feature: 'mock_tests', unit: 'count', limit: 1, used: 0, remaining: 1, resets_at: '2027-01-01T00:00:00Z' }), NOW)
    expect(one.title).toBe('IELTS mock tests this month')
    expect(one.usage).toBe('0 of 1 used')
    expect(one.remaining).toBe('1 test left')
    const many = describeAllowance(make({ feature: 'mock_tests', unit: 'count', limit: 8, used: 5, remaining: 3 }), NOW)
    expect(many.remaining).toBe('3 tests left')
    expect(describeAllowance(make({ feature: 'ai_text_requests', unit: 'count', limit: 30, used: 29, remaining: 1 }), NOW).remaining).toBe('1 check left')
  })

  it('says when it resets, by clock time if soon and by date if later', () => {
    expect(describeAllowance(make({ resets_at: '2026-12-16T00:00:00Z' }), NOW).resets).toContain('Resets at')
    expect(describeAllowance(make({ resets_at: '2027-01-01T00:00:00Z' }), NOW).resets).toContain('Resets on')
    expect(describeAllowance(make({ resets_at: 'garbage' }), NOW).resets).toBe('')
  })

  it('never divides by zero or exceeds 100 percent', () => {
    expect(describeAllowance(make({ limit: 0, used: 0, remaining: 0 }), NOW).percentUsed).toBe(100)
    expect(describeAllowance(make({ used: 900, remaining: 0 }), NOW).percentUsed).toBe(100)
  })
})
