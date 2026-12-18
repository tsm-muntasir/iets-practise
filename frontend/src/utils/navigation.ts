/**
 * Leaves the app for the payment provider's page. Only an https address is followed, so a wrong or tampered
 * reply cannot send the learner somewhere unexpected. Kept in its own module so tests can replace it.
 */
export function isSafePaymentUrl(url: string): boolean {
  try {
    return new URL(url).protocol === 'https:'
  } catch {
    return false
  }
}

export function goToPaymentPage(url: string): boolean {
  if (!isSafePaymentUrl(url)) return false
  window.location.assign(url)
  return true
}
