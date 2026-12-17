import { describe, expect, it } from 'vitest'

import { describeDue, describeScore, describeStreak, RATINGS } from './learning'

describe('RATINGS', () => {
  it('offers four buttons that run from failure to easy, all within SM-2’s 0 to 5', () => {
    expect(RATINGS.map((r) => r.label)).toEqual(['Again', 'Hard', 'Good', 'Easy'])
    expect(RATINGS.map((r) => r.quality)).toEqual([1, 3, 4, 5])
  })
})

describe('describeDue', () => {
  const now = new Date('2026-12-17T10:00:00Z')
  it('says when a word is due', () => {
    expect(describeDue({ due_at: '2026-12-17T09:00:00Z' }, now)).toBe('Due now')
    expect(describeDue({ due_at: '2026-12-18T09:00:00Z' }, now)).toBe('Due tomorrow')
    expect(describeDue({ due_at: '2026-12-23T10:00:00Z' }, now)).toBe('Due in 6 days')
    expect(describeDue({ due_at: 'nope' }, now)).toBe('')
  })
})

describe('describeStreak', () => {
  it('encourages without overstating', () => {
    expect(describeStreak(0, false)).toBe('Practise today to start a streak.')
    expect(describeStreak(1, true)).toBe('1 day in a row. Well done today.')
    expect(describeStreak(4, false)).toBe('4 days in a row. Practise today to keep it.')
  })
})

describe('describeScore', () => {
  it('reports the score plainly', () => {
    expect(describeScore(3, 5)).toBe('3 out of 5.')
    expect(describeScore(5, 5)).toBe('5 out of 5. Every answer was right.')
  })
})
