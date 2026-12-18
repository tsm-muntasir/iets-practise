import { describeValues, niceMax, scale, ticks } from '../../utils/charts'
import { DataTable } from './DataTable'

const W = 560
const H = 220
const PAD = { top: 12, right: 12, bottom: 34, left: 40 }

/**
 * Vertical bars. The chart is an image for sighted readers, and the numbers are always available as a table.
 * With no values it says so instead of drawing an empty frame.
 */
export function BarChart({
  title,
  kind,
  unit,
  labels,
  values,
  floor = 1,
  reference,
  decimals = 0,
}: {
  title: string
  /** "Measured" or "Estimated", shown beside the title so the two are never confused. */
  kind: 'Measured' | 'Estimated'
  unit: string
  labels: readonly string[]
  values: readonly number[]
  floor?: number
  reference?: { value: number; label: string }
  decimals?: number
}) {
  const hasData = values.some((v) => v > 0)
  const top = niceMax([...values, ...(reference ? [reference.value] : [])], floor)
  const domain = { min: 0, max: top }
  const innerW = W - PAD.left - PAD.right
  const slot = values.length > 0 ? innerW / values.length : innerW
  const barW = Math.min(36, slot * 0.6)
  const y = (v: number) => scale(v, domain, H - PAD.bottom, PAD.top)

  return (
    <figure className="chart" aria-label={title}>
      <figcaption className="chart-title">
        <span>{title}</span> <span className={`badge ${kind === 'Estimated' ? 'text-bg-warning' : 'text-bg-secondary'}`}>{kind}</span>
      </figcaption>
      {!hasData && !reference ? (
        <p className="chart-empty">Nothing to show yet.</p>
      ) : (
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={describeValues(title, unit, values)} className="chart-svg">
          {ticks(domain, 4).map((t) => (
            <g key={t}>
              <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} className="chart-grid" />
              <text x={PAD.left - 6} y={y(t) + 4} textAnchor="end" className="chart-axis">
                {Number(t.toFixed(decimals))}
              </text>
            </g>
          ))}
          {values.map((v, i) => {
            const cx = PAD.left + slot * i + slot / 2
            return (
              <g key={labels[i] ?? i}>
                <rect x={cx - barW / 2} y={y(v)} width={barW} height={Math.max(0, H - PAD.bottom - y(v))} className="chart-bar" />
                <text x={cx} y={H - PAD.bottom + 16} textAnchor="middle" className="chart-axis">
                  {labels[i]}
                </text>
              </g>
            )
          })}
          {reference && (
            <g>
              <line x1={PAD.left} x2={W - PAD.right} y1={y(reference.value)} y2={y(reference.value)} className="chart-target" />
              <text x={W - PAD.right} y={y(reference.value) - 4} textAnchor="end" className="chart-axis">
                {reference.label}
              </text>
            </g>
          )}
        </svg>
      )}
      <DataTable
        caption={`${title}, as numbers`}
        columns={['Label', unit]}
        rows={values.map((v, i) => [labels[i] ?? '', Number(v.toFixed(decimals))])}
      />
    </figure>
  )
}
