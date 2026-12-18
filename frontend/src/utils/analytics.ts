import type { CriteriaBands, Progress, Report } from '../types/analytics'
import type { Line } from '../components/charts/LineChart'
import { shortDate } from './charts'

export const CRITERION_NAMES: Record<string, string> = {
  fluency_coherence: 'Fluency and coherence',
  lexical_resource: 'Lexical resource',
  grammar_range_accuracy: 'Grammatical range and accuracy',
}

/** One line per scoring method. The learner is told when the method changed, instead of seeing one false trend. */
export function bandLines(progress: Progress): Line[] {
  return progress.estimated.series.map((s, i) => ({
    label:
      progress.estimated.series.length === 1
        ? 'Overall band'
        : `Overall band, scoring method ${i + 1} of ${progress.estimated.series.length}`,
    points: s.points.filter((p) => p.overall !== null).map((p) => ({ date: p.date, value: p.overall as number })),
  }))
}

export function methodChangeNote(progress: Progress): string | null {
  const n = progress.estimated.series.length
  if (n < 2) return null
  const when = progress.estimated.series[1]?.points[0]?.date
  return `The way scores are made changed${when ? ` on ${shortDate(when)}` : ''}. Scores before and after are shown as separate lines and should not be compared.`
}

export function wpmLine(progress: Progress): Line[] {
  const points = progress.measured.mock_signals
    .filter((s) => s.words_per_minute !== null)
    .map((s) => ({ date: s.date, value: s.words_per_minute as number }))
  return points.length ? [{ label: 'Words per minute', points }] : []
}

export function weekLabels(progress: Progress): string[] {
  return progress.weeks.map(shortDate)
}

export function criteriaValues(criteria: CriteriaBands): { labels: string[]; values: number[] } {
  const keys = Object.keys(CRITERION_NAMES).filter((k) => criteria[k as keyof CriteriaBands] !== undefined)
  return {
    labels: keys.map((k) => (CRITERION_NAMES[k] ?? k).split(' ')[0] ?? k),
    values: keys.map((k) => criteria[k as keyof CriteriaBands] as number),
  }
}

/** "+2", "-1.5" or "no change". Counts and minutes only: never used for bands. */
export function describeChange(value: number, unit: string): string {
  if (value === 0) return 'no change from the period before'
  const sign = value > 0 ? '+' : '−'
  return `${sign}${Math.abs(value)} ${unit} on the period before`
}

export function reportTitle(report: Report): string {
  return report.kind === 'weekly'
    ? `Week of ${shortDate(report.start)}`
    : new Date(`${report.start}T00:00:00Z`).toLocaleDateString('en', { month: 'long', year: 'numeric', timeZone: 'UTC' })
}

/** Moves a report's anchor one period back or forward. Dates are ISO strings. */
export function shiftAnchor(report: Report, direction: -1 | 1): string {
  const start = new Date(`${report.start}T00:00:00Z`)
  if (report.kind === 'weekly') {
    start.setUTCDate(start.getUTCDate() + 7 * direction)
  } else {
    start.setUTCMonth(start.getUTCMonth() + direction, 1)
  }
  return start.toISOString().slice(0, 10)
}
