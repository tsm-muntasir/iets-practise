import type { AccessToken } from '../types/api'
import { normalizeApiError } from '../utils/errors'

/**
 * Holds the short-lived access token in memory only. It is never written to localStorage or
 * sessionStorage, so injected scripts cannot read it from storage. The long-lived refresh token
 * lives in an HttpOnly cookie that JavaScript cannot see.
 *
 * Refreshing is single-flight: if ten requests discover an expired token at once, one refresh
 * request is sent and all ten wait for it.
 */

export interface TokenManagerOptions {
  /** Performs POST /auth/refresh. May throw the raw HTTP error. */
  refresh: () => Promise<AccessToken>
  sleep?: (ms: number) => Promise<void>
  now?: () => number
  /** How many times to retry when another tab is refreshing at the same moment. */
  maxRaceRetries?: number
  raceDelayMs?: number
}

const SESSION_ENDED_CODES = new Set(['invalid_refresh', 'session_revoked'])

export class SessionEndedError extends Error {
  readonly code: string

  constructor(code: string) {
    super('Session ended')
    this.name = 'SessionEndedError'
    this.code = code
  }
}

export class TokenManager {
  private token: string | null = null
  private expiresAtMs = 0
  private inflight: Promise<string> | null = null
  private listeners = new Set<() => void>()
  private readonly options: TokenManagerOptions
  private readonly sleep: (ms: number) => Promise<void>
  private readonly now: () => number
  private readonly maxRaceRetries: number
  private readonly raceDelayMs: number

  constructor(options: TokenManagerOptions) {
    this.options = options
    this.sleep = options.sleep ?? ((ms) => new Promise((resolve) => setTimeout(resolve, ms)))
    this.now = options.now ?? Date.now
    this.maxRaceRetries = options.maxRaceRetries ?? 3
    this.raceDelayMs = options.raceDelayMs ?? 400
  }

  getToken(): string | null {
    return this.token
  }

  setToken(token: string, expiresAt: string): void {
    this.token = token
    const parsed = Date.parse(expiresAt)
    this.expiresAtMs = Number.isNaN(parsed) ? this.now() + 60_000 : parsed
  }

  clear(): void {
    this.token = null
    this.expiresAtMs = 0
  }

  /** True when there is no token or it expires within `skewMs`. */
  needsRefresh(skewMs = 30_000): boolean {
    return this.token === null || this.expiresAtMs - this.now() <= skewMs
  }

  /** Called once whenever a refresh proves the session is over (expired, revoked, or reused). */
  onSessionEnded(listener: () => void): () => void {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  refresh(): Promise<string> {
    if (this.inflight) return this.inflight
    this.inflight = this.doRefresh().finally(() => {
      this.inflight = null
    })
    return this.inflight
  }

  private async doRefresh(): Promise<string> {
    for (let attempt = 0; ; attempt += 1) {
      try {
        const result = await this.options.refresh()
        this.setToken(result.access_token, result.expires_at)
        return result.access_token
      } catch (raw) {
        const error = normalizeApiError(raw)
        if (error.code === 'refresh_in_progress' && attempt < this.maxRaceRetries) {
          await this.sleep(this.raceDelayMs)
          continue
        }
        if (SESSION_ENDED_CODES.has(error.code)) {
          this.clear()
          this.listeners.forEach((listener) => listener())
          throw new SessionEndedError(error.code)
        }
        throw raw
      }
    }
  }
}
