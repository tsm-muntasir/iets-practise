import { describe, expect, it } from 'vitest'

import { clockAnnouncement, clockOffsetMs, formatClock, secondsUntil } from './examClock'

describe('clockOffsetMs', () => {
  it('is how far the device clock is behind the server', () => {
    expect(clockOffsetMs('2026-12-15T10:00:05.000Z', Date.parse('2026-12-15T10:00:00.000Z'))).toBe(5000)
    expect(clockOffsetMs('2026-12-15T10:00:00.000Z', Date.parse('2026-12-15T10:00:07.000Z'))).toBe(-7000)
  })
  it('ignores a time it cannot read', () => {
    expect(clockOffsetMs('nonsense', 1000)).toBe(0)
  })
})

describe('secondsUntil', () => {
  const deadline = '2026-12-15T10:01:00.000Z'
  it('counts down against the server clock, not the device clock', () => {
    const deviceNow = Date.parse('2026-12-15T09:50:00.000Z') // a device clock ten minutes slow
    const offset = clockOffsetMs('2026-12-15T10:00:30.000Z', deviceNow)
    expect(secondsUntil(deadline, deviceNow, offset)).toBe(30)
  })
  it('rounds up so the display reaches zero only when time is up', () => {
    const now = Date.parse('2026-12-15T10:00:59.200Z')
    expect(secondsUntil(deadline, now, 0)).toBe(1)
  })
  it('never goes negative and is null without a deadline', () => {
    expect(secondsUntil(deadline, Date.parse('2026-12-15T11:00:00Z'), 0)).toBe(0)
    expect(secondsUntil(null, 0, 0)).toBeNull()
    expect(secondsUntil('bad', 0, 0)).toBeNull()
  })
})

describe('formatClock', () => {
  it('shows minutes and padded seconds', () => {
    expect(formatClock(75)).toBe('1:15')
    expect(formatClock(5)).toBe('0:05')
    expect(formatClock(120)).toBe('2:00')
    expect(formatClock(-3)).toBe('0:00')
  })
})

describe('clockAnnouncement', () => {
  it('speaks only a few milestones', () => {
    expect(clockAnnouncement(60)).toBe('1 minute left.')
    expect(clockAnnouncement(30)).toBe('30 seconds left.')
    expect(clockAnnouncement(10)).toBe('10 seconds left.')
    expect(clockAnnouncement(0)).toBe('Time is up.')
    expect(clockAnnouncement(37)).toBe('')
    expect(clockAnnouncement(null)).toBe('')
  })
})
