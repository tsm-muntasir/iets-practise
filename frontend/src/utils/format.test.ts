import { describe, expect, it } from 'vitest'

import { describeUserAgent, formatDate, timeAgo } from './format'

describe('describeUserAgent', () => {
  it('names common browsers and systems', () => {
    expect(describeUserAgent('Mozilla/5.0 (Windows NT 10.0; Win64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36')).toBe('Chrome on Windows')
    expect(describeUserAgent('Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/120.0 Safari/537.36 Edg/120.0')).toBe('Edge on Windows')
    expect(describeUserAgent('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit Version/17.0 Safari/604.1')).toBe('Safari on iOS')
    expect(describeUserAgent('Mozilla/5.0 (Linux; Android 14) Chrome/120.0 Mobile Safari/537.36')).toBe('Chrome on Android')
    expect(describeUserAgent('Mozilla/5.0 (X11; Linux x86_64; rv:121.0) Gecko/20100101 Firefox/121.0')).toBe('Firefox on Linux')
  })

  it('copes with missing or odd values', () => {
    expect(describeUserAgent(null)).toBe('Unknown device')
    expect(describeUserAgent('curl/8.0')).toBe('Browser')
  })
})

describe('timeAgo', () => {
  const now = new Date('2026-12-15T12:00:00Z')
  it('describes elapsed time', () => {
    expect(timeAgo('2026-12-15T11:59:50Z', now)).toBe('just now')
    expect(timeAgo('2026-12-15T11:55:00Z', now)).toBe('5 minutes ago')
    expect(timeAgo('2026-12-15T11:00:00Z', now)).toBe('1 hour ago')
    expect(timeAgo('2026-12-13T12:00:00Z', now)).toBe('2 days ago')
  })

  it('never shows a negative time and tolerates bad input', () => {
    expect(timeAgo('2026-12-16T12:00:00Z', now)).toBe('just now')
    expect(timeAgo('not a date', now)).toBe('')
  })
})

describe('formatDate', () => {
  it('formats and tolerates bad input', () => {
    expect(formatDate('2026-12-15T12:00:00Z')).toContain('2026')
    expect(formatDate('nope')).toBe('')
  })
})
