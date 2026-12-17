/** Chart arithmetic with no DOM and no library, so every rule can be tested. */

export interface Domain {
  min: number
  max: number
}

/** A top for a bar chart axis: the data's maximum rounded up to a tidy step, never below `floor`. */
export function niceMax(values: readonly number[], floor = 1): number {
  const max = Math.max(floor, ...values.filter((v) => Number.isFinite(v)))
  const magnitude = 10 ** Math.floor(Math.log10(max))
  for (const step of [1, 2, 2.5, 5, 10]) {
    if (max <= step * magnitude) return step * magnitude
  }
  return 10 * magnitude
}

/** Maps a value in `domain` to a position in `[from, to]`. A flat domain maps to the middle. */
export function scale(value: number, domain: Domain, from: number, to: number): number {
  if (domain.max === domain.min) return (from + to) / 2
  return from + ((value - domain.min) / (domain.max - domain.min)) * (to - from)
}

/**
 * The vertical range for band charts. Always whole and half bands, at least two bands tall so a single
 * score does not look like a cliff, and never outside 0 to 9. A target band is included when given.
 */
export function bandDomain(values: readonly number[], target: number | null): Domain {
  const all = [...values, ...(target === null ? [] : [target])]
  if (all.length === 0) return { min: 4, max: 9 }
  let min = Math.floor((Math.min(...all) - 0.5) * 2) / 2
  let max = Math.ceil((Math.max(...all) + 0.5) * 2) / 2
  min = Math.max(0, min)
  max = Math.min(9, max)
  if (max - min < 2) {
    min = Math.max(0, max - 2)
    max = Math.min(9, min + 2)
  }
  return { min, max }
}

export interface Point {
  x: number
  y: number
}

/** An SVG path through the points. An empty list gives an empty path, and one point a single move. */
export function linePath(points: readonly Point[]): string {
  return points.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ')
}

/** Evenly spaced tick values from min to max, `count` of them (at least 2). */
export function ticks(domain: Domain, count: number): number[] {
  const n = Math.max(2, count)
  return Array.from({ length: n }, (_, i) => domain.min + ((domain.max - domain.min) * i) / (n - 1))
}

/** "2026-12-14" becomes "14 Dec". Anything that is not a date comes back unchanged. */
export function shortDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  if (!match) return iso
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  return `${Number(match[3])} ${months[Number(match[2]) - 1] ?? ''}`
}

/** Days since 1970 for a calendar date, so chart positions are proportional to the time between scores. */
export function dayNumber(iso: string): number {
  const [y, m, d] = iso.split('-').map(Number)
  return Math.round(Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1) / 86_400_000)
}

/** One sentence a screen reader can use in place of the picture. */
export function describeValues(label: string, unit: string, values: readonly number[]): string {
  if (values.length === 0) return `${label}: no data yet.`
  const last = values[values.length - 1] as number
  const peak = Math.max(...values)
  return `${label}: ${values.length} values, latest ${last} ${unit}, highest ${peak} ${unit}.`
}
