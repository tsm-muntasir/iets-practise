import { bandDomain, dayNumber, describeValues, linePath, scale, shortDate, ticks } from '../../utils/charts'
import { DataTable } from './DataTable'

const W = 560
const H = 240
const PAD = { top: 14, right: 14, bottom: 34, left: 40 }
const SHAPES = ['circle', 'square', 'diamond'] as const

export interface Line {
  /** What this line is, for the legend and the table. */
  label: string
  points: { date: string; value: number }[]
}

/**
 * Lines against time. Each line is drawn on its own and never joined to another, so a break in the data (a
 * change in how scores are made, say) is a real gap in the picture. Lines differ by dash and marker as well
 * as by colour.
 */
export function LineChart({
  title,
  kind,
  unit,
  lines,
  target,
  bands = false,
  min = 0,
  decimals = 1,
}: {
  title: string
  kind: 'Measured' | 'Estimated'
  unit: string
  lines: readonly Line[]
  target?: { value: number; label: string } | null
  /** Use the band scale (whole and half bands, within 0 to 9). */
  bands?: boolean
  min?: number
  decimals?: number
}) {
  const all = lines.flatMap((l) => l.points)
  const values = all.map((p) => p.value)
  const days = all.map((p) => dayNumber(p.date))
  const domain = bands
    ? bandDomain(values, target?.value ?? null)
    : { min, max: Math.max(min + 1, Math.ceil(Math.max(0, ...values) * 1.15)) }
  const first = days.length ? Math.min(...days) : 0
  const last = days.length ? Math.max(...days) : 0
  const x = (d: string) => scale(dayNumber(d), { min: first, max: last }, PAD.left + 8, W - PAD.right - 8)
  const y = (v: number) => scale(v, domain, H - PAD.bottom, PAD.top)
  const rows = lines.flatMap((l) => l.points.map((p) => [`${shortDate(p.date)}`, l.label, Number(p.value.toFixed(decimals))]))

  return (
    <figure className="chart" aria-label={title}>
      <figcaption className="chart-title">
        <span>{title}</span> <span className={`badge ${kind === 'Estimated' ? 'text-bg-warning' : 'text-bg-secondary'}`}>{kind}</span>
      </figcaption>
      {all.length === 0 ? (
        <p className="chart-empty">Nothing to show yet.</p>
      ) : (
        <>
          <svg
            viewBox={`0 0 ${W} ${H}`}
            role="img"
            aria-label={`${describeValues(title, unit, values)} ${lines.length > 1 ? `${lines.length} separate lines.` : ''}`.trim()}
            className="chart-svg"
          >
            {ticks(domain, 5).map((t) => (
              <g key={t}>
                <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} className="chart-grid" />
                <text x={PAD.left - 6} y={y(t) + 4} textAnchor="end" className="chart-axis">
                  {Number(t.toFixed(1))}
                </text>
              </g>
            ))}
            {target && (
              <g>
                <line x1={PAD.left} x2={W - PAD.right} y1={y(target.value)} y2={y(target.value)} className="chart-target" />
                <text x={W - PAD.right} y={y(target.value) - 4} textAnchor="end" className="chart-axis">
                  {target.label}
                </text>
              </g>
            )}
            {lines.map((line, li) => (
              <g key={line.label} className={`chart-line chart-line-${li % 3}`}>
                <path d={linePath(line.points.map((p) => ({ x: x(p.date), y: y(p.value) })))} fill="none" />
                {line.points.map((p) => (
                  <Marker key={`${p.date}-${p.value}`} shape={SHAPES[li % SHAPES.length] ?? 'circle'} cx={x(p.date)} cy={y(p.value)} />
                ))}
              </g>
            ))}
            {[first, last].map((d, i) => {
              const iso = all.find((p) => dayNumber(p.date) === d)?.date
              return iso && (i === 0 || first !== last) ? (
                <text key={d} x={x(iso)} y={H - PAD.bottom + 18} textAnchor={i === 0 ? 'start' : 'end'} className="chart-axis">
                  {shortDate(iso)}
                </text>
              ) : null
            })}
          </svg>
          {lines.length > 1 && (
            <ul className="chart-legend list-unstyled small">
              {lines.map((l, i) => (
                <li key={l.label}>
                  <span className={`chart-key chart-line-${i % 3}`} aria-hidden="true" /> {l.label}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      <DataTable caption={`${title}, as numbers`} columns={['Date', 'Line', unit]} rows={rows} />
    </figure>
  )
}

function Marker({ shape, cx, cy }: { shape: (typeof SHAPES)[number]; cx: number; cy: number }) {
  if (shape === 'square') return <rect x={cx - 4} y={cy - 4} width={8} height={8} />
  if (shape === 'diamond') return <polygon points={`${cx},${cy - 5} ${cx + 5},${cy} ${cx},${cy + 5} ${cx - 5},${cy}`} />
  return <circle cx={cx} cy={cy} r={4} />
}
