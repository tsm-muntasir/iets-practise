/**
 * Only allow redirects to paths inside this app. A `next` parameter taken from the URL must
 * never be able to send a user to another site after login (open redirect).
 */
export function safeRedirectPath(candidate: string | null | undefined, fallback = '/app'): string {
  if (!candidate) return fallback
  // Must start with a single "/", must not be protocol-relative ("//host") or contain
  // backslashes, control characters, or a scheme.
  if (!candidate.startsWith('/') || candidate.startsWith('//')) return fallback
  if (candidate.includes('\\') || hasControlCharacter(candidate)) return fallback
  try {
    const parsed = new URL(candidate, 'https://app.invalid')
    if (parsed.origin !== 'https://app.invalid') return fallback
    return parsed.pathname + parsed.search + parsed.hash
  } catch {
    return fallback
  }
}

function hasControlCharacter(value: string): boolean {
  for (let i = 0; i < value.length; i += 1) {
    const code = value.charCodeAt(i)
    if (code <= 0x1f || code === 0x7f) return true
  }
  return false
}
