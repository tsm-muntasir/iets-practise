import { describe, expect, it } from 'vitest'

import { bandDomain, dayNumber, describeValues, linePath, niceMax, scale, shortDate, ticks } from './charts'

describe('niceMax', () => {
  it('rounds the top of an axis up to a tidy number', () => {
    expect(niceMax([3, 7, 12])).toBe(20)
    expect(niceMax([0.4])).toBe(1)
    expect(niceMax([140])).toBe(200)
    expect(niceMax([5])).toBe(5)
  })
  it('never goes below the floor, even with no data', () => {
    expect(niceMax([], 7)).toBe(10)
    expect(niceMax([0, 0, 0], 5)).toBe(5)
  })
  it('ignores values that are not numbers', () => {
    expect(niceMax([Number.NaN, 3])).toBe(5)
  })
})

describe('scale', () => {
  it('maps a value across a range, in either direction', () => {
    expect(scale(5, { min: 0, max: 10 }, 0, 100)).toBe(50)
    expect(scale(2, { min: 0, max: 10 }, 100, 0)).toBe(80) // an SVG y axis runs downwards
  })
  it('puts a flat domain in the middle and does not divide by zero', () => {
    expect(scale(6, { min: 6, max: 6 }, 0, 100)).toBe(50)
  })
})

describe('bandDomain', () => {
  it('stays on whole and half bands and gives a single score room', () => {
    expect(bandDomain([6.5], null)).toEqual({ min: 5, max: 7 })
    const d = bandDomain([5.5, 6.5, 7], 8)
    expect(d.min).toBe(5) // 5.5 less half a band
    expect(d.max).toBe(8.5)
    expect((d.max - d.min) * 2 === Math.round((d.max - d.min) * 2)).toBe(true)
  })
  it('never leaves 0 to 9', () => {
    expect(bandDomain([0.5], null).min).toBe(0)
    expect(bandDomain([9], null).max).toBe(9)
    expect(bandDomain([8.5, 9], 9)).toEqual({ min: 7, max: 9 })
  })
  it('has a sensible default with no scores at all', () => {
    expect(bandDomain([], null)).toEqual({ min: 4, max: 9 })
  })
  it('makes room for a target outside the scores', () => {
    expect(bandDomain([5], 7.5).max).toBe(8)
  })
})

describe('linePath', () => {
  it('builds a path and copes with nothing and one point', () => {
    expect(linePath([])).toBe('')
    expect(linePath([{ x: 1, y: 2 }])).toBe('M1.0 2.0')
    expect(linePath([{ x: 0, y: 10 }, { x: 5.55, y: 4 }])).toBe('M0.0 10.0 L5.5 4.0')
  })
})

describe('ticks', () => {
  it('spreads values evenly and always includes both ends', () => {
    expect(ticks({ min: 0, max: 10 }, 3)).toEqual([0, 5, 10])
    expect(ticks({ min: 4, max: 6 }, 1)).toEqual([4, 6])
  })
})

describe('dates', () => {
  it('shortens an ISO date and leaves other text alone', () => {
    expect(shortDate('2026-12-14')).toBe('14 Dec')
    expect(shortDate('2026-01-02')).toBe('2 Jan')
    expect(shortDate('soon')).toBe('soon')
  })
  it('numbers days so spacing follows real time', () => {
    expect(dayNumber('2026-12-15') - dayNumber('2026-12-08')).toBe(7)
    expect(dayNumber('2027-01-01') - dayNumber('2026-12-31')).toBe(1)
  })
})

describe('describeValues', () => {
  it('summarises a series for a screen reader', () => {
    expect(describeValues('Minutes', 'minutes', [10, 25, 5])).toBe('Minutes: 3 values, latest 5 minutes, highest 25 minutes.')
    expect(describeValues('Minutes', 'minutes', [])).toBe('Minutes: no data yet.')
  })
})
