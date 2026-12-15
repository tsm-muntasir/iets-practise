import { describe, expect, it } from 'vitest'

import type { AccessToken } from '../types/api'
import { SessionEndedError, TokenManager } from './tokenManager'

const token = (n: number, ttlMs = 15 * 60_000, now = 1_000_000): AccessToken => ({
  access_token: `token-${n}`,
  token_type: 'bearer',
  expires_at: new Date(now + ttlMs).toISOString(),
})

const httpError = (status: number, code: string) => ({ response: { status, data: { error: { code, message: code } } } })

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

async function capture(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise
  } catch (error) {
    return error
  }
  throw new Error('expected the promise to reject')
}

describe('TokenManager', () => {
  it('stores the token in memory and clears it', () => {
    const tm = new TokenManager({ refresh: async () => token(1), now: () => 1_000_000 })
    expect(tm.getToken()).toBeNull()
    tm.setToken('abc', new Date(1_000_000 + 900_000).toISOString())
    expect(tm.getToken()).toBe('abc')
    tm.clear()
    expect(tm.getToken()).toBeNull()
  })

  it('needs a refresh when empty, or inside the expiry skew', () => {
    let now = 1_000_000
    const tm = new TokenManager({ refresh: async () => token(1), now: () => now })
    expect(tm.needsRefresh()).toBe(true)
    tm.setToken('abc', new Date(now + 120_000).toISOString())
    expect(tm.needsRefresh()).toBe(false)
    now += 100_000 // 20 s left, inside the 30 s skew
    expect(tm.needsRefresh()).toBe(true)
  })

  it('shares one refresh request between concurrent callers', async () => {
    let calls = 0
    const gate = deferred<AccessToken>()
    const tm = new TokenManager({
      refresh: () => {
        calls += 1
        return gate.promise
      },
    })
    const callers = [tm.refresh(), tm.refresh(), tm.refresh()]
    expect(calls).toBe(1)
    gate.resolve(token(7))
    expect(await Promise.all(callers)).toEqual(['token-7', 'token-7', 'token-7'])
    expect(tm.getToken()).toBe('token-7')
  })

  it('allows a new refresh after the previous one finished', async () => {
    let calls = 0
    const tm = new TokenManager({ refresh: async () => token(++calls) })
    await tm.refresh()
    await tm.refresh()
    expect(calls).toBe(2)
  })

  it('retries when another tab is refreshing, then succeeds', async () => {
    const sleeps: number[] = []
    let calls = 0
    const tm = new TokenManager({
      refresh: async () => {
        calls += 1
        if (calls <= 2) throw httpError(409, 'refresh_in_progress')
        return token(3)
      },
      sleep: async (ms) => {
        sleeps.push(ms)
      },
    })
    expect(await tm.refresh()).toBe('token-3')
    expect(calls).toBe(3)
    expect(sleeps.length).toBe(2)
  })

  it('gives up on a persistent race and surfaces the original error without ending the session', async () => {
    let ended = 0
    const tm = new TokenManager({
      refresh: async () => {
        throw httpError(409, 'refresh_in_progress')
      },
      sleep: async () => {},
      maxRaceRetries: 2,
    })
    tm.onSessionEnded(() => {
      ended += 1
    })
    const error = await capture(tm.refresh())
    expect(error instanceof SessionEndedError).toBe(false)
    expect(ended).toBe(0)
  })

  it('ends the session when the refresh token is invalid or was reused', async () => {
    for (const code of ['invalid_refresh', 'session_revoked']) {
      let ended = 0
      const tm = new TokenManager({
        refresh: async () => {
          throw httpError(401, code)
        },
      })
      tm.setToken('old', new Date(Date.now() + 60_000).toISOString())
      tm.onSessionEnded(() => {
        ended += 1
      })
      const error = await capture(tm.refresh())
      expect(error instanceof SessionEndedError).toBe(true)
      expect((error as SessionEndedError).code).toBe(code)
      expect(tm.getToken()).toBeNull()
      expect(ended).toBe(1)
    }
  })

  it('does not end the session on a network failure, and keeps the token', async () => {
    const tm = new TokenManager({
      refresh: async () => {
        throw new Error('Network Error')
      },
    })
    tm.setToken('keep', new Date(Date.now() + 60_000).toISOString())
    let ended = 0
    tm.onSessionEnded(() => {
      ended += 1
    })
    const error = await capture(tm.refresh())
    expect(error instanceof SessionEndedError).toBe(false)
    expect(ended).toBe(0)
    expect(tm.getToken()).toBe('keep')
  })

  it('stops notifying listeners after they unsubscribe', async () => {
    const tm = new TokenManager({
      refresh: async () => {
        throw httpError(401, 'invalid_refresh')
      },
    })
    let ended = 0
    const off = tm.onSessionEnded(() => {
      ended += 1
    })
    off()
    await capture(tm.refresh())
    expect(ended).toBe(0)
  })
})
