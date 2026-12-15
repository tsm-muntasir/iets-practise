import { describe, expect, it } from 'vitest'

import { COOKIES, DRAFT_BANNER, LEGAL_DOCUMENTS, LEGAL_VERSION, PRIVACY, RETENTION, TERMS, findLegalDocument, placeholdersIn } from './legal'

function textOf(doc: (typeof LEGAL_DOCUMENTS)[number]): string {
  return [doc.title, doc.summary, ...doc.sections.flatMap((s) => [s.heading, ...(s.paragraphs ?? []), ...(s.bullets ?? [])])].join('\n')
}

describe('legal drafts', () => {
  it('has the four documents the owner asked for', () => {
    expect(LEGAL_DOCUMENTS.map((d) => d.slug)).toEqual(['terms', 'privacy', 'cookies', 'retention'])
    expect(findLegalDocument('privacy')).toBe(PRIVACY)
    expect(findLegalDocument('nope')).toBeUndefined()
  })

  it('is plainly marked as an unreviewed draft', () => {
    expect(DRAFT_BANNER).toContain('not been reviewed by a lawyer')
    expect(DRAFT_BANNER).toContain('not in force')
  })

  it('matches the consent version the backend stores', () => {
    expect(LEGAL_VERSION).toBe('2026-12-draft')
  })

  it('never claims legal compliance or review', () => {
    for (const doc of LEGAL_DOCUMENTS) {
      const text = textOf(doc).toLowerCase()
      for (const claim of ['gdpr compliant', 'fully compliant', 'we comply with', 'legally binding', 'reviewed by counsel', 'approved by']) {
        expect(text.includes(claim)).toBe(false)
      }
    }
  })

  it('leaves the facts only the business or a lawyer can supply as visible placeholders', () => {
    expect(placeholdersIn(PRIVACY).length > 3).toBe(true)
    expect(placeholdersIn(TERMS).length > 3).toBe(true)
    expect(placeholdersIn(PRIVACY).includes('[COMPANY LEGAL NAME]')).toBe(true)
    expect(placeholdersIn(TERMS).includes('[GOVERNING LAW, COURTS AND DISPUTE PROCESS: to be completed by the lawyer.]')).toBe(true)
  })

  it('keeps the promises the product is built on', () => {
    const privacy = textOf(PRIVACY)
    expect(privacy).toContain('do not use your recordings or transcripts to train AI models')
    expect(privacy).toContain('do not sell your personal data')
    expect(privacy).toContain('aged 16 and over')
    expect(privacy).toContain('we do not ask for your date of birth')
    expect(textOf(TERMS)).toContain('not official IELTS scores')
    expect(textOf(TERMS)).toContain('must be 16 or older')
  })

  it('describes only the one essential cookie the app sets', () => {
    expect(textOf(COOKIES)).toContain('sm_refresh')
    expect(textOf(COOKIES)).toContain('No analytics or tracking cookies')
  })

  it('states the retention periods the product implements', () => {
    const text = textOf(RETENTION)
    expect(text).toContain('90 days by default and between 0 and 365')
    expect(text).toContain('Expired sessions are removed after 30 days')
    expect(text).toContain('7 days after they expire or are used')
  })

  it('has unique, non-empty sections', () => {
    for (const doc of LEGAL_DOCUMENTS) {
      expect(doc.sections.length > 3).toBe(true)
      expect(new Set(doc.sections.map((s) => s.heading)).size).toBe(doc.sections.length)
      for (const s of doc.sections) expect((s.paragraphs?.length ?? 0) + (s.bullets?.length ?? 0) > 0).toBe(true)
    }
  })
})
