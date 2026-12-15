import { describe, expect, it } from 'vitest'

import type { Me } from '../types/api'
import { dailyGoalText, daysUntil, examCountdown, firstName, greeting, nextSteps, targetBandText } from './dashboard'

const NOW = new Date(2026, 11, 15, 10, 0, 0) // 15 Dec 2026, local time

function me(over: Partial<Me> = {}): Me {
  return {
    id: 'x', email: 'a@b.co', email_verified: true, has_password: true, status: 'active', roles: [], goals: [], onboarding_completed: true, created_at: '',
    profile: { full_name: 'Ada Lovelace', native_language: null, country: null, timezone: 'UTC', current_level: null, ielts_status: null, ielts_module: null, target_band: null, exam_date: null, daily_minutes: null, onboarding_completed_at: null },
    preferences: { accent: 'en-GB', tts_voice: null, feedback_mode: 'natural', recording_retention_days: 90, email_reminders: true, reminder_time: null },
    ...over,
  }
}

describe('greeting and names', () => {
  it('uses the time of day', () => {
    expect(greeting('Ada', 8)).toBe('Good morning, Ada')
    expect(greeting('Ada', 13)).toBe('Good afternoon, Ada')
    expect(greeting('Ada', 20)).toBe('Good evening, Ada')
    expect(greeting('Ada', 2)).toBe('Hello, Ada')
    expect(greeting('', 9)).toBe('Good morning')
  })

  it('takes the first name safely', () => {
    expect(firstName('  Abdur   Rahman ')).toBe('Abdur')
    expect(firstName('')).toBe('')
  })
})

describe('exam countdown', () => {
  it('counts calendar days, not hours', () => {
    expect(daysUntil('2026-12-15', NOW)).toBe(0)
    expect(daysUntil('2026-12-16', new Date(2026, 11, 15, 23, 59))).toBe(1)
    expect(daysUntil('2026-12-14', NOW)).toBe(-1)
    expect(daysUntil('2027-01-01', NOW)).toBe(17)
  })

  it('handles bad input', () => {
    expect(Number.isNaN(daysUntil('nonsense', NOW))).toBe(true)
    expect(examCountdown(null, NOW)).toBeNull()
    expect(examCountdown('nonsense', NOW)).toBeNull()
  })

  it('words the countdown sensibly', () => {
    expect(examCountdown('2026-12-15', NOW)).toBe('Your exam is today')
    expect(examCountdown('2026-12-16', NOW)).toBe('Your exam is tomorrow')
    expect(examCountdown('2026-12-20', NOW)).toBe('5 days until your exam')
    expect(examCountdown('2027-02-15', NOW)).toContain('weeks until your exam')
    expect(examCountdown('2026-12-01', NOW)).toBe('Your exam date has passed')
  })
})

describe('profile text', () => {
  it('describes the daily goal', () => {
    expect(dailyGoalText(null)).toBe('Not set')
    expect(dailyGoalText(30)).toBe('30 minutes a day')
    expect(dailyGoalText(60)).toBe('1 hour a day')
  })

  it('formats the target band and never invents one', () => {
    expect(targetBandText('7.0')).toBe('7.0')
    expect(targetBandText('6.5')).toBe('6.5')
    expect(targetBandText(null)).toBe('Not set')
    expect(targetBandText('abc')).toBe('Not set')
  })
})

describe('nextSteps', () => {
  it('puts onboarding first for a new account, then email confirmation', () => {
    const steps = nextSteps(me({ onboarding_completed: false, email_verified: false }))
    expect(steps.map((s) => s.id)).toEqual(['onboarding', 'verify'])
  })

  it('suggests only what matches the learner goals', () => {
    const steps = nextSteps(me({ goals: ['ielts_speaking', 'grammar'] }))
    expect(steps.map((s) => s.id)).toEqual(['mock', 'grammar'])
  })

  it('suggests nothing invented when there is nothing to suggest', () => {
    expect(nextSteps(me({ goals: [] }))).toEqual([])
  })

  it('is honest that practice modules are not available yet', () => {
    for (const step of nextSteps(me({ goals: ['ielts_speaking'] }))) expect(step.detail).toContain('coming release')
  })
})
