import { describe, expect, it } from 'vitest'

import { isApiError, normalizeApiError, passwordProblems } from './errors'

const http = (status: number, error?: Record<string, unknown>, headers: Record<string, unknown> = {}) => ({
  response: { status, data: error ? { error } : undefined, headers },
})

describe('normalizeApiError', () => {
  it('reads the backend error envelope', () => {
    const e = normalizeApiError(http(401, { code: 'invalid_credentials', message: 'Incorrect email or password.', request_id: 'r1' }))
    expect(e.status).toBe(401)
    expect(e.code).toBe('invalid_credentials')
    expect(e.message).toBe('Incorrect email or password.')
    expect(e.requestId).toBe('r1')
    expect(e.isNetworkError).toBe(false)
  })

  it('treats a missing response as a network error with a friendly message', () => {
    const e = normalizeApiError(new Error('Network Error'))
    expect(e.status).toBe(0)
    expect(e.code).toBe('network_error')
    expect(e.isNetworkError).toBe(true)
    expect(e.message).toContain('could not reach the server')
    expect(e.message).not.toContain('Network Error')
  })

  it('maps server validation details to per-field messages', () => {
    const e = normalizeApiError(
      http(422, {
        code: 'validation_error',
        message: 'Some fields are invalid.',
        details: { fields: [{ field: 'email', message: 'value is not a valid email address' }, { field: 'x' }] },
      }),
    )
    expect(e.fieldErrors).toEqual({ email: 'value is not a valid email address' })
  })

  it('reads Retry-After from the header, then from the body', () => {
    expect(normalizeApiError(http(429, { code: 'rate_limited', message: 'm' }, { 'retry-after': '42' })).retryAfterSeconds).toBe(42)
    expect(normalizeApiError(http(429, { code: 'rate_limited', message: 'm', details: { retry_after_seconds: 7 } })).retryAfterSeconds).toBe(7)
    expect(normalizeApiError(http(429, { code: 'rate_limited', message: 'm' })).retryAfterSeconds).toBeNull()
  })

  it('does not leak raw server text for unstructured 5xx responses', () => {
    const e = normalizeApiError({ response: { status: 502, data: '<html>Bad gateway at 10.0.0.5</html>' } })
    expect(e.code).toBe('http_502')
    expect(e.message).not.toContain('10.0.0.5')
  })

  it('is idempotent', () => {
    const once = normalizeApiError(http(404, { code: 'not_found', message: 'Nope' }))
    expect(isApiError(once)).toBe(true)
    expect(normalizeApiError(once)).toBe(once)
  })

  it('survives garbage input', () => {
    for (const junk of [null, undefined, 'text', 42, {}, []]) {
      expect(normalizeApiError(junk).isNetworkError).toBe(true)
    }
  })

  it('extracts password problems', () => {
    const e = normalizeApiError(http(422, { code: 'weak_password', message: 'm', details: { problems: ['Too short.', 5, 'Too common.'] } }))
    expect(passwordProblems(e)).toEqual(['Too short.', 'Too common.'])
    expect(passwordProblems(normalizeApiError(http(422, { code: 'x', message: 'm' })))).toEqual([])
  })
})
