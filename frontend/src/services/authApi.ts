import type { AccessToken, LoginSession, MessageResponse, Me, RegisterBody } from '../types/api'
import { CSRF_HEADERS, http, tokens } from './apiClient'

/** Thin wrappers around the auth endpoints. Errors arrive already normalised as `ApiError`. */

export async function register(body: RegisterBody): Promise<MessageResponse> {
  return (await http.post<MessageResponse>('/auth/register', body)).data
}

export async function login(email: string, password: string): Promise<void> {
  const { data } = await http.post<AccessToken>('/auth/login', { email, password })
  tokens.setToken(data.access_token, data.expires_at)
}

/** Used on page load: the refresh cookie may still be valid even though memory is empty. */
export async function restoreSession(): Promise<boolean> {
  try {
    await tokens.refresh()
    return true
  } catch {
    return false
  }
}

export async function logout(): Promise<void> {
  try {
    await http.post('/auth/logout', null, { headers: CSRF_HEADERS })
  } finally {
    tokens.clear()
  }
}

export async function logoutAll(): Promise<void> {
  try {
    await http.post('/auth/logout-all')
  } finally {
    tokens.clear()
  }
}

export async function verifyEmail(token: string): Promise<MessageResponse> {
  return (await http.post<MessageResponse>('/auth/verify-email', { token })).data
}

export async function resendVerification(): Promise<MessageResponse> {
  return (await http.post<MessageResponse>('/auth/resend-verification')).data
}

export async function forgotPassword(email: string): Promise<MessageResponse> {
  return (await http.post<MessageResponse>('/auth/forgot-password', { email })).data
}

export async function resetPassword(token: string, newPassword: string): Promise<MessageResponse> {
  return (await http.post<MessageResponse>('/auth/reset-password', { token, new_password: newPassword })).data
}

export async function startGoogle(acceptTerms: boolean, confirmAge: boolean): Promise<string> {
  const { data } = await http.post<{ authorization_url: string }>('/auth/google/start', {
    accept_terms: acceptTerms,
    confirm_age: confirmAge,
  })
  return data.authorization_url
}

export async function completeGoogle(code: string, state: string): Promise<void> {
  const { data } = await http.post<AccessToken>('/auth/google/callback', { code, state })
  tokens.setToken(data.access_token, data.expires_at)
}

export async function fetchMe(): Promise<Me> {
  return (await http.get<Me>('/users/me')).data
}

export async function changePassword(currentPassword: string, newPassword: string): Promise<MessageResponse> {
  return (
    await http.post<MessageResponse>('/auth/change-password', {
      current_password: currentPassword,
      new_password: newPassword,
    })
  ).data
}

export async function listSessions(): Promise<LoginSession[]> {
  return (await http.get<LoginSession[]>('/auth/sessions')).data
}

export async function revokeSession(id: string): Promise<void> {
  await http.delete(`/auth/sessions/${id}`)
}

export async function cancelDeletion(token: string): Promise<MessageResponse> {
  return (await http.post<MessageResponse>('/auth/cancel-deletion', { token })).data
}
