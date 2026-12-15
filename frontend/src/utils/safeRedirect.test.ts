import { describe, expect, it } from 'vitest'

import { safeRedirectPath } from './safeRedirect'

describe('safeRedirectPath', () => {
  it('keeps in-app paths, queries and hashes', () => {
    expect(safeRedirectPath('/app/ielts')).toBe('/app/ielts')
    expect(safeRedirectPath('/app/practice?topic=food#top')).toBe('/app/practice?topic=food#top')
  })

  it('falls back when there is nothing to redirect to', () => {
    expect(safeRedirectPath(null)).toBe('/app')
    expect(safeRedirectPath(undefined)).toBe('/app')
    expect(safeRedirectPath('')).toBe('/app')
    expect(safeRedirectPath('', '/custom')).toBe('/custom')
  })

  it('refuses other origins and tricks', () => {
    const hostile = [
      'https://evil.example',
      'http://evil.example/app',
      '//evil.example',
      '///evil.example',
      '/\\evil.example',
      '\\\\evil.example',
      'javascript:alert(1)',
      'evil.example',
      '/app\nSet-Cookie: x=1',
      '/app\u0000',
      'data:text/html,hi',
    ]
    for (const url of hostile) expect(safeRedirectPath(url)).toBe('/app')
  })
})
