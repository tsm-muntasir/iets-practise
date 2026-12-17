import { describe, expect, it } from 'vitest'

import type { Progress, Report } from '../types/analytics'
import { bandLines, criteriaValues, describeChange, methodChangeNote, reportTitle, shiftAnchor, wpmLine } from './analytics'

const base = (series: Progress['estimated']['series']): Progress => ({
  history_days: null,
  window_start: null,
  weeks: ['2026-12-07', '2026-12-14'],
  measured: {
    speaking_minutes: [0, 0],
    practice_days: [0, 0],
    mock_tests: [0, 0],
    tutor_conversations: [0, 0],
    words_added: [0, 0],
    word_reviews: [0, 0],
    mistakes: [0, 0],
    words_in_notebook: [0, 0],
    mock_signals: [],
  },
  estimated: { score_label: 'x', target_band: null, series },
})

const series = (method: string, points: [string, number | null][]) => ({
  rubric_version: 'r',
  scoring_method: method,
  points: points.map(([date, overall], i) => ({ id: `${method}${i}`, date, overall, criteria: {} })),
})

describe('bandLines', () => {
  it('draws one line per scoring method and never joins two methods', () => {
    const p = base([series('m1', [['2026-11-01', 5.5], ['2026-11-15', 6]]), series('m2', [['2026-12-01', 7]])])
    const lines = bandLines(p)
    expect(lines.length).toBe(2)
    expect(lines[0]?.label).toBe('Overall band, scoring method 1 of 2')
    expect(lines.map((l) => l.points.length)).toEqual([2, 1])
  })
  it('names a single series plainly and leaves out scores with no overall band', () => {
    const lines = bandLines(base([series('m1', [['2026-11-01', null], ['2026-11-15', 6]])]))
    expect(lines[0]?.label).toBe('Overall band')
    expect(lines[0]?.points).toEqual([{ date: '2026-11-15', value: 6 }])
  })
  it('has no lines when there are no scores', () => {
    expect(bandLines(base([]))).toEqual([])
  })
})

describe('methodChangeNote', () => {
  it('says so when the method changed, and when', () => {
    const p = base([series('m1', [['2026-11-01', 5]]), series('m2', [['2026-12-01', 7]])])
    expect(methodChangeNote(p)).toContain('changed on 1 Dec')
    expect(methodChangeNote(p)).toContain('should not be compared')
  })
  it('says nothing when there is one method or none', () => {
    expect(methodChangeNote(base([series('m1', [['2026-11-01', 5]])]))).toBeNull()
    expect(methodChangeNote(base([]))).toBeNull()
  })
})

describe('wpmLine', () => {
  it('uses only the tests where speed was measured', () => {
    const p = base([])
    p.measured.mock_signals = [
      { id: 'a', date: '2026-12-01', words_per_minute: 110, fillers_per_100_words: 1, word_count: 300 },
      { id: 'b', date: '2026-12-08', words_per_minute: null, fillers_per_100_words: null, word_count: 10 },
    ]
    expect(wpmLine(p)).toEqual([{ label: 'Words per minute', points: [{ date: '2026-12-01', value: 110 }] }])
    expect(wpmLine(base([]))).toEqual([])
  })
})

describe('criteriaValues', () => {
  it('lists only the criteria that were assessed, in a fixed order', () => {
    expect(criteriaValues({ grammar_range_accuracy: 6, fluency_coherence: 7 })).toEqual({
      labels: ['Fluency', 'Grammatical'],
      values: [7, 6],
    })
    expect(criteriaValues({})).toEqual({ labels: [], values: [] })
  })
})

describe('describeChange', () => {
  it('states a change in counts plainly', () => {
    expect(describeChange(0, 'minutes')).toBe('no change from the period before')
    expect(describeChange(20.5, 'minutes')).toBe('+20.5 minutes on the period before')
    expect(describeChange(-3, 'words')).toBe('−3 words on the period before')
  })
})

describe('report navigation', () => {
  const weekly = { kind: 'weekly', start: '2026-12-14' } as Report
  const monthly = { kind: 'monthly', start: '2026-01-01' } as Report
  it('moves by a week or a month', () => {
    expect(shiftAnchor(weekly, -1)).toBe('2026-12-07')
    expect(shiftAnchor(weekly, 1)).toBe('2026-12-21')
    expect(shiftAnchor(monthly, -1)).toBe('2025-12-01')
    expect(shiftAnchor(monthly, 1)).toBe('2026-02-01')
  })
  it('titles a week by its first day and a month by its name', () => {
    expect(reportTitle(weekly)).toBe('Week of 14 Dec')
    expect(reportTitle(monthly)).toBe('January 2026')
  })
})
