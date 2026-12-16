import { describe, expect, it } from 'vitest'

import { checkCapability, classifyMediaError, pickMimeType } from './recorder'

describe('pickMimeType', () => {
  it('takes the first supported type in order of preference', () => {
    expect(pickMimeType(() => true)).toBe('audio/webm;codecs=opus')
    expect(pickMimeType((t) => t === 'audio/mp4')).toBe('audio/mp4')
    expect(pickMimeType((t) => t.startsWith('audio/ogg'))).toBe('audio/ogg;codecs=opus')
  })
  it('is null when nothing is supported', () => {
    expect(pickMimeType(() => false)).toBeNull()
  })
})

describe('classifyMediaError', () => {
  it('turns browser error names into things a learner can act on', () => {
    expect(classifyMediaError('NotAllowedError').code).toBe('denied')
    expect(classifyMediaError('NotFoundError').code).toBe('no_device')
    expect(classifyMediaError('NotReadableError').code).toBe('in_use')
    expect(classifyMediaError('SomethingNew').code).toBe('failed')
    expect(classifyMediaError(undefined).code).toBe('failed')
  })
  it('always gives a title and a way forward', () => {
    for (const name of ['NotAllowedError', 'NotFoundError', 'NotReadableError', 'x']) {
      const e = classifyMediaError(name)
      expect(e.title.length > 5).toBe(true)
      expect(e.help.length > 20).toBe(true)
    }
  })
})

describe('checkCapability', () => {
  const ok = { secureContext: true, hasGetUserMedia: true, hasMediaRecorder: true, mimeType: 'audio/webm' }
  it('accepts a capable browser', () => {
    expect(checkCapability(ok)).toEqual({ ok: true, error: null })
  })
  it('explains an insecure page before anything else', () => {
    expect(checkCapability({ ...ok, secureContext: false, hasMediaRecorder: false }).error?.code).toBe('insecure')
  })
  it('reports a browser without recording support', () => {
    expect(checkCapability({ ...ok, hasMediaRecorder: false }).error?.code).toBe('unsupported')
    expect(checkCapability({ ...ok, mimeType: null }).error?.code).toBe('unsupported')
  })
})
