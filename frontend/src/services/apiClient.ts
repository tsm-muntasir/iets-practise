import axios, { type AxiosError, type AxiosRequestConfig, type InternalAxiosRequestConfig } from 'axios'

import type { AccessToken } from '../types/api'
import { type ApiError, normalizeApiError } from '../utils/errors'
import { SessionEndedError, TokenManager } from './tokenManager'

/**
 * The single HTTP client for the app. It attaches the in-memory access token, refreshes it
 * shortly before it expires (or once after a 401), and normalises every error to `ApiError`.
 *
 * Endpoints that rely on the refresh cookie (refresh, logout) must send `X-Requested-With`,
 * which the backend checks as CSRF protection.
 */

const baseURL = `${import.meta.env.VITE_API_BASE_URL ?? ''}/api/v1`
export const CSRF_HEADERS = { 'X-Requested-With': 'XMLHttpRequest' } as const

/** Endpoints that never carry an access token. */
const PUBLIC_PATHS = new Set([
  '/auth/register',
  '/auth/login',
  '/auth/refresh',
  '/auth/logout',
  '/auth/forgot-password',
  '/auth/reset-password',
  '/auth/verify-email',
  '/auth/cancel-deletion',
  '/plans',
  '/contact',
  '/auth/google/start',
  '/auth/google/callback',
])

const isPublic = (url: string | undefined): boolean => PUBLIC_PATHS.has((url ?? '').split('?')[0] ?? '')

// A separate instance for the refresh call, so it never passes through the interceptors below.
const bare = axios.create({ baseURL, withCredentials: true, timeout: 15_000 })

export const tokens = new TokenManager({
  refresh: async () => (await bare.post<AccessToken>('/auth/refresh', null, { headers: CSRF_HEADERS })).data,
})

export const http = axios.create({ baseURL, withCredentials: true, timeout: 30_000 })

function sessionEndedError(): ApiError {
  return normalizeApiError({
    response: {
      status: 401,
      data: { error: { code: 'session_ended', message: 'Your session has ended. Please log in again.' } },
    },
  })
}

http.interceptors.request.use(async (config: InternalAxiosRequestConfig) => {
  if (isPublic(config.url)) return config
  if (tokens.getToken() !== null && tokens.needsRefresh()) {
    try {
      await tokens.refresh()
    } catch (error) {
      if (error instanceof SessionEndedError) throw error
      // A transient failure. Send the request anyway, and the 401 path below gets one more try.
    }
  }
  const token = tokens.getToken()
  if (token) config.headers.set('Authorization', `Bearer ${token}`)
  return config
})

type Retriable = AxiosRequestConfig & { _retried?: boolean }

const RETRY_ON = new Set(['token_expired', 'not_authenticated', 'invalid_token'])

http.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (error instanceof SessionEndedError) throw sessionEndedError()
    const axiosError = error as AxiosError
    const original = axiosError.config as Retriable | undefined
    const normalized = normalizeApiError(axiosError)

    const canRetry =
      original !== undefined &&
      !original._retried &&
      !isPublic(original.url) &&
      normalized.status === 401 &&
      RETRY_ON.has(normalized.code)
    if (canRetry) {
      original._retried = true
      try {
        await tokens.refresh()
      } catch (refreshError) {
        throw refreshError instanceof SessionEndedError ? sessionEndedError() : normalizeApiError(refreshError)
      }
      return http.request(original)
    }
    throw normalized
  },
)
