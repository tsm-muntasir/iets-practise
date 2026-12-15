import type { Entitlements, Plan, PlanPrice } from '../types/api'

/** Minor units (cents, paisa) to a localised currency string. */
export function formatMoney(amountMinor: number, currency: string, locale = 'en'): string {
  const fractionDigits = new Intl.NumberFormat(locale, { style: 'currency', currency }).resolvedOptions().maximumFractionDigits ?? 2
  return new Intl.NumberFormat(locale, { style: 'currency', currency }).format(amountMinor / 10 ** fractionDigits)
}

export function describePrice(price: PlanPrice, locale = 'en'): string {
  const money = formatMoney(price.amount_minor, price.currency, locale)
  if (price.kind === 'recurring') return `${money} per ${price.interval === 'year' ? 'year' : 'month'}`
  return `${money} for ${price.duration_days} days`
}

export function priceLines(plan: Plan, locale = 'en'): string[] {
  return plan.prices.map((p) => describePrice(p, locale))
}

function minutesText(minutes: number): string {
  return minutes >= 60 && minutes % 60 === 0 ? `${minutes / 60} hours` : `${minutes} minutes`
}

/** Feature list built from the limits the server enforces, so the page cannot disagree with the product. */
export function featureLines(e: Entitlements): string[] {
  const lines = [
    `${minutesText(e.speaking_minutes_per_day)} of AI speaking practice per day`,
    `${e.mock_tests_per_month} full IELTS mock ${e.mock_tests_per_month === 1 ? 'test' : 'tests'} per month`,
    e.report_detail === 'detailed' ? 'Detailed speaking feedback' : 'Basic speaking feedback',
    e.grammar_vocab_analysis === 'full' ? 'Full grammar and vocabulary analysis' : 'Basic grammar and vocabulary tools',
  ]
  if (e.pronunciation_lab) lines.push('Pronunciation Lab')
  lines.push(
    e.analytics_level === 'advanced'
      ? 'Advanced learning analytics'
      : e.analytics_level === 'standard'
        ? 'Progress analytics'
        : 'Basic progress dashboard',
  )
  if (e.study_plan) lines.push('Personalised study plan')
  if (e.priority_processing) lines.push('Priority processing')
  lines.push(e.history_days === null ? 'Full practice history' : `Practice history for ${e.history_days} days`)
  return lines
}

export const PRICING_NOTE =
  'Limits are launch settings and may change as we learn how learners use the service. Prices will be shown here before paid plans open.'
