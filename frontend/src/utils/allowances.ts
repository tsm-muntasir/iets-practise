import type { Allowance } from '../types/api'

export interface AllowanceView {
  key: Allowance['feature']
  title: string
  /** "6 of 10 minutes used" */
  usage: string
  /** "4 minutes left" */
  remaining: string
  percentUsed: number
  tone: 'ok' | 'warn' | 'full'
  resets: string
}

const TITLES: Record<Allowance['feature'], string> = {
  speaking_seconds: 'AI speaking practice today',
  mock_tests: 'IELTS mock tests this month',
  ai_text_requests: 'AI text checks today',
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

function minutes(seconds: number): string {
  if (seconds <= 0) return '0 minutes'
  if (seconds < 60) return 'less than a minute'
  return plural(Math.floor(seconds / 60), 'minute', 'minutes')
}

/** `now` and `locale` are injectable so the output is testable. Times are shown in the learner's own time zone. */
export function describeAllowance(a: Allowance, now: Date, locale = 'en'): AllowanceView {
  const seconds = a.unit === 'seconds'
  const percentUsed = a.limit <= 0 ? 100 : Math.min(100, Math.round((a.used / a.limit) * 100))
  const usage = seconds
    ? `${Math.floor(a.used / 60)} of ${Math.floor(a.limit / 60)} minutes used`
    : `${a.used} of ${a.limit} used`
  const remaining =
    a.remaining <= 0
      ? 'None left'
      : seconds
        ? `${minutes(a.remaining)} left`
        : `${plural(a.remaining, a.feature === 'mock_tests' ? 'test' : 'check', a.feature === 'mock_tests' ? 'tests' : 'checks')} left`

  const reset = new Date(a.resets_at)
  const sameDay = reset.getTime() - now.getTime() < 24 * 3_600_000
  const resets = Number.isNaN(reset.getTime())
    ? ''
    : sameDay
      ? `Resets at ${new Intl.DateTimeFormat(locale, { hour: 'numeric', minute: '2-digit' }).format(reset)}`
      : `Resets on ${new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'long' }).format(reset)}`

  return {
    key: a.feature,
    title: TITLES[a.feature],
    usage,
    remaining,
    percentUsed,
    tone: a.warning === 'exhausted' ? 'full' : a.warning === 'near_limit' ? 'warn' : 'ok',
    resets,
  }
}
