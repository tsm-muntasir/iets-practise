import { describe, expect, it } from 'vitest'

import type { Me } from '../types/api'
import {
  EMPTY_ONBOARDING,
  GOALS,
  STEPS,
  TARGET_BANDS,
  formFromMe,
  toOnboardingBody,
  toggleGoal,
  validateOnboardingStep,
  type OnboardingForm,
} from './onboarding'

const TODAY = '2026-12-15'
const filled: OnboardingForm = {
  nativeLanguage: 'Bengali',
  level: 'B1',
  ieltsStatus: 'preparing',
  ieltsModule: 'academic',
  targetBand: '7.0',
  examDate: '2027-03-01',
  dailyMinutes: 30,
  goals: ['ielts_speaking', 'fluency'],
}

describe('wizard definition', () => {
  it('covers all nine onboarding data points exactly once across the steps', () => {
    const fields = STEPS.flatMap((s) => [...s.fields]).sort()
    expect(fields).toEqual(['dailyMinutes', 'examDate', 'goals', 'ieltsModule', 'ieltsStatus', 'level', 'nativeLanguage', 'targetBand'])
  })

  it('offers exactly the seven goals from the product spec', () => {
    expect(GOALS.length).toBe(7)
  })

  it('offers half-band targets from 4.0 to 9.0', () => {
    expect(TARGET_BANDS[0]).toBe('4.0')
    expect(TARGET_BANDS[TARGET_BANDS.length - 1]).toBe('9.0')
    expect(TARGET_BANDS.length).toBe(11)
    expect(TARGET_BANDS.includes('7.5')).toBe(true)
    expect(TARGET_BANDS.includes('7.3')).toBe(false)
  })
})

describe('validateOnboardingStep', () => {
  it('requires first language and level on step one', () => {
    expect(Object.keys(validateOnboardingStep(0, EMPTY_ONBOARDING, TODAY)).sort()).toEqual(['level', 'nativeLanguage'])
    expect(Object.keys(validateOnboardingStep(0, filled, TODAY)).length).toBe(0)
  })

  it('only asks for module and band when the learner is planning IELTS', () => {
    const notPlanning = { ...filled, ieltsStatus: 'not_planning' as const, ieltsModule: '' as const, targetBand: '', examDate: '' }
    expect(Object.keys(validateOnboardingStep(1, notPlanning, TODAY)).length).toBe(0)
    const planning = { ...filled, ieltsModule: '' as const, targetBand: '' }
    expect(Object.keys(validateOnboardingStep(1, planning, TODAY)).sort()).toEqual(['ieltsModule', 'targetBand'])
  })

  it('treats a booked test the same as preparing', () => {
    const booked = { ...filled, ieltsStatus: 'booked' as const, targetBand: '' }
    expect(validateOnboardingStep(1, booked, TODAY).targetBand).toBeDefined()
  })

  it('rejects a past exam date, accepts today, and rejects a date when not planning', () => {
    expect(validateOnboardingStep(1, { ...filled, examDate: '2026-12-14' }, TODAY).examDate).toContain('today or later')
    expect(validateOnboardingStep(1, { ...filled, examDate: TODAY }, TODAY).examDate).toBeUndefined()
    expect(validateOnboardingStep(1, { ...filled, ieltsStatus: 'taken', examDate: '2027-01-01' }, TODAY).examDate).toBeDefined()
  })

  it('rejects malformed dates', () => {
    for (const bad of ['2027-13-45', '01/03/2027', 'tomorrow']) {
      expect(validateOnboardingStep(1, { ...filled, examDate: bad }, TODAY).examDate).toBeDefined()
    }
  })

  it('requires at least one goal and a daily time', () => {
    expect(validateOnboardingStep(2, { ...filled, goals: [] }, TODAY).goals).toBeDefined()
    expect(validateOnboardingStep(3, { ...filled, dailyMinutes: 0 }, TODAY).dailyMinutes).toBeDefined()
    expect(Object.keys(validateOnboardingStep(3, filled, TODAY)).length).toBe(0)
  })

  it('returns no errors for an unknown step', () => {
    expect(Object.keys(validateOnboardingStep(99, EMPTY_ONBOARDING, TODAY)).length).toBe(0)
  })
})

describe('toOnboardingBody', () => {
  it('builds the API body, trimming the language', () => {
    expect(toOnboardingBody({ ...filled, nativeLanguage: '  Bengali ' }, 'Asia/Dhaka')).toEqual({
      native_language: 'Bengali',
      current_level: 'B1',
      ielts_status: 'preparing',
      ielts_module: 'academic',
      target_band: '7.0',
      exam_date: '2027-03-01',
      daily_minutes: 30,
      goals: ['ielts_speaking', 'fluency'],
      timezone: 'Asia/Dhaka',
    })
  })

  it('drops IELTS details that do not apply, even if they are still in the form', () => {
    const body = toOnboardingBody({ ...filled, ieltsStatus: 'not_planning' })
    expect(body.ielts_module).toBeNull()
    expect(body.target_band).toBeNull()
    expect(body.exam_date).toBeNull()
  })

  it('refuses an incomplete form instead of sending half a profile', () => {
    let thrown = false
    try {
      toOnboardingBody(EMPTY_ONBOARDING)
    } catch {
      thrown = true
    }
    expect(thrown).toBe(true)
  })

  it('does not share the goals array with the form', () => {
    const body = toOnboardingBody(filled)
    body.goals.push('grammar')
    expect(filled.goals.length).toBe(2)
  })
})

describe('formFromMe and toggleGoal', () => {
  const me = {
    profile: {
      native_language: 'Hindi',
      current_level: 'B2',
      ielts_status: 'booked',
      ielts_module: 'general',
      target_band: '6.5',
      exam_date: '2027-02-02',
      daily_minutes: 15,
    },
    goals: ['grammar'],
  } as unknown as Me

  it('pre-fills from saved data', () => {
    expect(formFromMe(me)).toEqual({
      nativeLanguage: 'Hindi',
      level: 'B2',
      ieltsStatus: 'booked',
      ieltsModule: 'general',
      targetBand: '6.5',
      examDate: '2027-02-02',
      dailyMinutes: 15,
      goals: ['grammar'],
    })
  })

  it('shows empty values for a fresh account', () => {
    const fresh = { profile: { native_language: null, current_level: null, ielts_status: null, ielts_module: null, target_band: null, exam_date: null, daily_minutes: null }, goals: [] } as unknown as Me
    expect(formFromMe(fresh)).toEqual(EMPTY_ONBOARDING)
  })

  it('toggles goals without mutating the input', () => {
    const start = ['grammar'] as const
    const added = toggleGoal([...start], 'fluency')
    expect(added).toEqual(['grammar', 'fluency'])
    expect(toggleGoal(added, 'grammar')).toEqual(['fluency'])
    expect(start.length).toBe(1)
  })
})
