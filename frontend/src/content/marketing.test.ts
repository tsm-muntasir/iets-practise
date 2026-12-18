import { describe, expect, it } from 'vitest'

import { APP_MODULES } from './navigation'
import {
  ABOUT_PARAGRAPHS,
  AFFILIATION_NOTICE,
  CONTACT_INTRO,
  FEATURES,
  HOW_IT_WORKS,
  IELTS_CRITERIA,
  IELTS_PARTS,
  SCORE_DISCLAIMER,
  SCORING_HONESTY,
} from './marketing'
import { PRICING_NOTE } from '../utils/plans'

function allMarketingText(): string[] {
  return [
    ...FEATURES.flatMap((f) => [f.title, f.body]),
    ...HOW_IT_WORKS.flatMap((s) => [s.title, s.body]),
    ...IELTS_PARTS.flatMap((p) => [p.title, p.body]),
    ...IELTS_CRITERIA.flatMap((c) => [c.name, c.body]),
    ...SCORING_HONESTY,
    ...ABOUT_PARAGRAPHS,
    CONTACT_INTRO,
    PRICING_NOTE,
    ...APP_MODULES.flatMap((m) => [m.summary, ...m.willInclude]),
  ]
}

// Words that would make a claim this product must not make. The disclaimer sentence itself uses
// "official" in a negation, so that exact sentence is exempt from the "official" rule only.
const FORBIDDEN: ReadonlyArray<{ pattern: RegExp; why: string }> = [
  { pattern: /guarantee/i, why: 'no guaranteed outcomes' },
  { pattern: /certified/i, why: 'not a certified examiner' },
  { pattern: /unlimited/i, why: 'AI usage is never unlimited' },
  { pattern: /\b\d{2,3}\s?%\s*(accura|reliab|correct)/i, why: 'no accuracy figures before calibration' },
  { pattern: /accurate(ly)? (to|as) (an? )?(real|official|ielts)/i, why: 'no claim of examiner-level accuracy' },
  { pattern: /(achieve|get|reach|score) (a )?band \d/i, why: 'no promised band' },
  { pattern: /\bofficial\b/i, why: 'only allowed in the disclaimer' },
]

describe('marketing copy', () => {
  it('never makes a claim the product must not make', () => {
    for (const text of allMarketingText()) {
      // Only these exact negated phrases may mention "official". Everything else is scanned in full.
      const scanned = text.replace(SCORE_DISCLAIMER, '').replace(/not an official IELTS (score|result)s?/gi, '')
      for (const rule of FORBIDDEN) {
        expect(rule.pattern.test(scanned)).toBe(false)
      }
    }
  })

  it('the score disclaimer is the owner-approved sentence', () => {
    expect(SCORE_DISCLAIMER).toBe('AI-generated practice estimate — not an official IELTS score.')
  })

  it('states that the product is independent of IELTS', () => {
    expect(AFFILIATION_NOTICE).toContain('not affiliated')
  })

  it('marks every unbuilt feature as coming, so the site cannot overstate what exists', () => {
    const available = FEATURES.filter((f) => f.status === 'available').map((f) => f.title)
    expect(available).toEqual(['Your plan and goals', 'You control your data'])
  })

  it('lists the four IELTS Speaking criteria and three parts', () => {
    expect(IELTS_CRITERIA.length).toBe(4)
    expect(IELTS_PARTS.map((p) => p.part)).toEqual(['Part 1', 'Part 2', 'Part 3'])
  })
})

describe('navigation', () => {
  it('has the eleven items from the product spec, in order', () => {
    expect(APP_MODULES.map((m) => m.label)).toEqual([
      'Overview', 'IELTS Mock Test', 'AI Speaking Tutor', 'Pronunciation Lab', 'Grammar Coach',
      'Vocabulary Builder', 'Daily Practice', 'Progress Analytics', 'Practice History', 'Subscription', 'Settings',
    ])
  })

  it('has unique ids and paths under /app', () => {
    expect(new Set(APP_MODULES.map((m) => m.id)).size).toBe(APP_MODULES.length)
    for (const m of APP_MODULES) expect(m.path.startsWith('/app')).toBe(true)
  })

  it('only the modules that exist today have no phase', () => {
    expect(APP_MODULES.filter((m) => m.phase === null).map((m) => m.id)).toEqual([
      'overview', 'ielts', 'tutor', 'grammar', 'vocabulary', 'practice', 'analytics', 'history', 'subscription', 'settings',
    ])
  })
})
