import { describe, expect, it } from 'vitest'

import { describeAuthError } from './authMessages'
import { normalizeApiError } from './errors'

const err = (status: number, code: string, message = 'server text', headers: Record<string, unknown> = {}) =>
  normalizeApiError({ response: { status, data: { error: { code, message } }, headers } })

describe('describeAuthError', () => {
  it('uses our own wording for known codes', () => {
    expect(describeAuthError(err(401, 'invalid_credentials'))).toBe('Incorrect email or password.')
    expect(describeAuthError(err(403, 'account_suspended'))).toContain('suspended')
  })

  it('turns Retry-After into minutes', () => {
    expect(describeAuthError(err(429, 'rate_limited', 'x', { 'retry-after': '600' }))).toContain('10 minutes')
    expect(describeAuthError(err(429, 'rate_limited', 'x', { 'retry-after': '20' }))).toContain('a minute')
    expect(describeAuthError(err(429, 'rate_limited'))).toContain('few minutes')
  })

  it('treats every ended-session code the same way', () => {
    for (const code of ['session_ended', 'session_revoked', 'invalid_refresh']) {
      expect(describeAuthError(err(401, code))).toContain('log in again')
    }
  })

  it('falls back to the server message for unknown codes', () => {
    expect(describeAuthError(err(400, 'something_new', 'Specific server text'))).toBe('Specific server text')
  })

  it('shows the friendly offline message for network errors', () => {
    expect(describeAuthError(normalizeApiError(new Error('Network Error')))).toContain('could not reach the server')
  })
})
