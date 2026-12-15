import type { ApiError } from './errors'

/** Human wording for auth failures. The server's `code` is stable, its `message` is a fallback. */
export function describeAuthError(error: ApiError): string {
  switch (error.code) {
    case 'invalid_credentials':
      return 'Incorrect email or password.'
    case 'rate_limited': {
      const seconds = error.retryAfterSeconds
      if (!seconds) return 'Too many attempts. Please wait a few minutes and try again.'
      const minutes = Math.ceil(seconds / 60)
      return minutes <= 1 ? 'Too many attempts. Please try again in a minute.' : `Too many attempts. Please try again in about ${minutes} minutes.`
    }
    case 'account_suspended':
      return 'This account has been suspended. Please contact support.'
    case 'session_ended':
    case 'session_revoked':
    case 'invalid_refresh':
      return 'Your session has ended. Please log in again.'
    case 'oauth_not_configured':
      return 'Google sign-in is not available right now.'
    case 'oauth_invalid_state':
      return 'That Google sign-in attempt expired. Please try again.'
    case 'oauth_email_unverified':
      return 'Your Google email address is not verified, so we cannot use it.'
    case 'oauth_unavailable':
      return 'Google could not be reached. Please try again.'
    case 'consent_required':
      return 'To create an account, accept the Terms and confirm you are 16 or older.'
    case 'invalid_token':
      return 'This link is invalid or has expired. Request a new one.'
    default:
      return error.message
  }
}
