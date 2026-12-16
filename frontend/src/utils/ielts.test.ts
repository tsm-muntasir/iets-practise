import { describe, expect, it } from 'vitest'

import type { MockTestView } from '../types/ielts'
import { describeBasis, describeMissing, formatBand, overallProgress, phaseTitle, reportIsSettled } from './ielts'

const view = (over: Partial<MockTestView>): MockTestView => ({
  id: 't',
  phase: 'part1',
  module: 'academic',
  accent: 'en-GB',
  server_time: '2026-12-15T10:00:00Z',
  phase_deadline_at: null,
  seconds_left: null,
  progress: { part1_total: 8, part1_done: 0, part3_total: 5, part3_done: 0 },
  question: null,
  cue_card: null,
  notes: null,
  can_start_speaking: false,
  report_status: 'pending',
  started_at: '2026-12-15T10:00:00Z',
  ...over,
})

describe('formatBand', () => {
  it('always shows one decimal, and says so when there is no score', () => {
    expect(formatBand(6)).toBe('6.0')
    expect(formatBand(6.5)).toBe('6.5')
    expect(formatBand(null)).toBe('Not scored')
  })
})

describe('describeBasis', () => {
  it('says how many criteria the overall band rests on', () => {
    expect(describeBasis('3_of_4')).toBe('Estimated from 3 of 4 criteria')
    expect(describeBasis('4_of_4')).toBe('Estimated from all 4 criteria')
    expect(describeBasis('garbage')).toBe('')
  })
})

describe('phaseTitle', () => {
  it('numbers questions from one and never past the total', () => {
    expect(phaseTitle(view({}))).toBe('Part 1, question 1 of 8')
    expect(phaseTitle(view({ progress: { part1_total: 8, part1_done: 3, part3_total: 5, part3_done: 0 } }))).toBe(
      'Part 1, question 4 of 8',
    )
    expect(phaseTitle(view({ phase: 'part2_prep' }))).toBe('Part 2, preparation')
    expect(phaseTitle(view({ phase: 'part3', progress: { part1_total: 8, part1_done: 8, part3_total: 5, part3_done: 2 } }))).toBe(
      'Part 3, question 3 of 5',
    )
  })
})

describe('overallProgress', () => {
  it('moves from 0 to 100 across the test', () => {
    expect(overallProgress(view({}))).toBe(0)
    expect(overallProgress(view({ phase: 'part3', progress: { part1_total: 8, part1_done: 8, part3_total: 5, part3_done: 0 } }))).toBe(
      Math.round((9 / 14) * 100),
    )
    expect(overallProgress(view({ phase: 'processing' }))).toBe(100)
  })
})

describe('describeMissing', () => {
  it('lists what is not set up in plain words', () => {
    expect(describeMissing(['speech_recognition'])).toBe('speech recognition')
    expect(describeMissing(['speech_recognition', 'ai_model', 'recording_storage'])).toBe(
      'speech recognition, the AI model and recording storage',
    )
    expect(describeMissing([])).toBe('')
  })
})

describe('reportIsSettled', () => {
  it('stops asking once the outcome is known', () => {
    expect(reportIsSettled('ready')).toBe(true)
    expect(reportIsSettled('failed')).toBe(true)
    expect(reportIsSettled('abandoned')).toBe(true)
    expect(reportIsSettled('pending')).toBe(false)
    expect(reportIsSettled('processing')).toBe(false)
    expect(reportIsSettled('not_ready')).toBe(false)
  })
})
