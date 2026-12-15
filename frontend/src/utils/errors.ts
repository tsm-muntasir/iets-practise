/**
 * Turns whatever the HTTP layer throws into one predictable shape. Duck-typed on purpose, so
 * this module has no dependency on Axios and can be tested on its own.
 */

export interface ApiError {
  /** HTTP status, or 0 when no response was received (offline, DNS, CORS, timeout). */
  status: number
  code: string
  message: string
  details: Record<string, unknown>
  requestId: string | null
  /** Server-side field problems, keyed by field name, when the server sent validation details. */
  fieldErrors: Record<string, string>
  /** Seconds to wait, from a 429 response. */
  retryAfterSeconds: number | null
  isNetworkError: boolean
}

interface MaybeHttpError {
  response?: { status?: number; data?: unknown; headers?: Record<string, unknown> }
  code?: string
  message?: string
}

const NETWORK_MESSAGE = 'We could not reach the server. Check your connection and try again.'
const GENERIC_MESSAGE = 'Something went wrong. Please try again.'

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

export function isApiError(value: unknown): value is ApiError {
  return isRecord(value) && value['__apiError'] === true
}

export function normalizeApiError(error: unknown): ApiError {
  if (isApiError(error)) return error
  const err: MaybeHttpError = isRecord(error) ? (error as MaybeHttpError) : {}
  const status = err.response?.status ?? 0

  if (!err.response) {
    return make({ status: 0, code: 'network_error', message: NETWORK_MESSAGE, isNetworkError: true })
  }

  const data = err.response.data
  const body = isRecord(data) && isRecord(data['error']) ? data['error'] : null
  const details = body && isRecord(body['details']) ? body['details'] : {}
  const fieldErrors: Record<string, string> = {}
  const fields = details['fields']
  if (Array.isArray(fields)) {
    for (const item of fields) {
      if (isRecord(item) && typeof item['field'] === 'string' && typeof item['message'] === 'string') {
        fieldErrors[item['field']] = item['message']
      }
    }
  }
  const retryHeader = err.response.headers?.['retry-after']
  const retry = Number(retryHeader)
  const retryFromBody = Number(details['retry_after_seconds'])
  const retryAfterSeconds = Number.isFinite(retry) && retry > 0 ? retry : Number.isFinite(retryFromBody) && retryFromBody > 0 ? retryFromBody : null

  return make({
    status,
    code: typeof body?.['code'] === 'string' ? body['code'] : `http_${status}`,
    message: typeof body?.['message'] === 'string' ? body['message'] : status >= 500 ? GENERIC_MESSAGE : `Request failed (${status}).`,
    details,
    requestId: typeof body?.['request_id'] === 'string' ? body['request_id'] : null,
    fieldErrors,
    retryAfterSeconds,
  })
}

function make(partial: Partial<ApiError> & Pick<ApiError, 'status' | 'code' | 'message'>): ApiError {
  const error: ApiError = {
    details: {},
    requestId: null,
    fieldErrors: {},
    retryAfterSeconds: null,
    isNetworkError: false,
    ...partial,
  }
  Object.defineProperty(error, '__apiError', { value: true, enumerable: false })
  return error
}

/** Password problems the server returns for a weak password, as a list. */
export function passwordProblems(error: ApiError): string[] {
  const problems = error.details['problems']
  return Array.isArray(problems) ? problems.filter((p): p is string => typeof p === 'string') : []
}
