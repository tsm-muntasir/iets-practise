import { useState } from 'react'
import { Link } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { BarChart } from '../../components/charts/BarChart'
import { LineChart } from '../../components/charts/LineChart'
import { AsyncView, Card, PageHeader, Stat } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { fetchOverview, fetchProgress, fetchReport } from '../../services/analyticsApi'
import type { Overview, Progress, Report } from '../../types/analytics'
import { bandLines, CRITERION_NAMES, criteriaValues, describeChange, methodChangeNote, reportTitle, shiftAnchor, weekLabels, wpmLine } from '../../utils/analytics'
import { describeStreak } from '../../utils/learning'
import { formatBand } from '../../utils/ielts'

export function AnalyticsPage() {
  const overview = useAsync(fetchOverview)
  const progress = useAsync(() => fetchProgress(12))

  return (
    <>
      <PageHeader
        title="Progress Analytics"
        subtitle="What you did, and how your estimated scores are changing. The two are kept apart on purpose."
        actions={
          <Link to="/app/history" className="btn btn-outline-primary">
            Practice history
          </Link>
        }
      />
      <AsyncView loading={overview.loading} error={overview.error} onRetry={overview.reload} label="Loading your progress">
        {overview.data && <OverviewSection data={overview.data} />}
      </AsyncView>

      <AsyncView loading={progress.loading} error={progress.error} onRetry={progress.reload} label="Loading your charts">
        {progress.data && <Charts progress={progress.data} target={overview.data?.estimated.target_band ?? null} criteria={overview.data?.estimated.criteria ?? {}} />}
      </AsyncView>

      <ReportSection />
    </>
  )
}

function OverviewSection({ data }: { data: Overview }) {
  const m = data.measured
  const e = data.estimated
  return (
    <>
      {data.history_days !== null && (
        <Alert kind="info">
          Your plan shows the last {data.history_days} days of practice. Older sessions are kept, and they are not shown here.
        </Alert>
      )}
      <div className="row g-3">
        <div className="col-lg-6">
          <Card title="What you did">
            <p className="small text-muted-sm">Measured. These are counts and times, not estimates.</p>
            <div className="row g-3">
              <div className="col-6"><Stat label="Streak" value={`${m.streak.current} days`} hint={describeStreak(m.streak.current, m.streak.active_today)} /></div>
              <div className="col-6"><Stat label="Days practised" value={m.practice_days} /></div>
              <div className="col-6"><Stat label="Minutes spoken" value={m.speaking_minutes} /></div>
              <div className="col-6"><Stat label="Sessions" value={m.sessions} hint={`${m.mock_tests} mock tests, ${m.tutor_conversations} conversations`} /></div>
              <div className="col-6"><Stat label="Words saved" value={m.words_in_notebook} /></div>
              <div className="col-6"><Stat label="Words learned" value={m.words_learned} /></div>
            </div>
          </Card>
        </div>
        <div className="col-lg-6">
          <Card title="Your estimated level">
            <p className="small fw-semibold">{e.score_label}</p>
            {e.latest_overall === null ? (
              <p className="mb-0">No scored mock test yet{data.history_days !== null ? ' in the days your plan shows' : ''}. Take one to get an estimate.</p>
            ) : (
              <>
                <Stat
                  label={`Latest estimated overall band${e.latest_date ? ` (${e.latest_date})` : ''}`}
                  value={formatBand(e.latest_overall)}
                  hint={e.target_band !== null ? `Target ${formatBand(e.target_band)}` : 'No target set. You can set one in Settings.'}
                />
                {e.progress_to_target !== null && (
                  <div className="mt-2">
                    <div
                      className="progress"
                      role="progressbar"
                      aria-label="Estimated progress to your target band"
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={Math.round(e.progress_to_target * 100)}
                    >
                      <div className="progress-bar" style={{ width: `${Math.round(e.progress_to_target * 100)}%` }} />
                    </div>
                    <p className="small text-muted-sm mt-1 mb-0">
                      {Math.round(e.progress_to_target * 100)}% of the way from your first score with the current scoring method to your target.
                    </p>
                  </div>
                )}
                {e.series_count > 1 && (
                  <p className="small text-muted-sm mt-2 mb-0">
                    The scoring method has changed {e.series_count - 1} {e.series_count === 2 ? 'time' : 'times'}. Only scores made the same way as your latest are compared.
                  </p>
                )}
              </>
            )}
          </Card>
        </div>
      </div>

      {data.recommendations.length > 0 && (
        <div className="mt-3">
          <Card title="What to work on next">
            <ul className="list-unstyled mb-0">
              {data.recommendations.map((r) => (
                <li key={r.kind} className="d-flex flex-wrap justify-content-between gap-2 py-2 border-bottom">
                  <div>
                    <div className="fw-semibold">
                      {r.title}
                      {r.estimated && <span className="badge text-bg-warning ms-2">Based on an estimate</span>}
                    </div>
                    <div className="small text-muted-sm">{r.reason}</div>
                  </div>
                  <Link to={r.path} className="btn btn-sm btn-outline-primary">
                    Go<span className="visually-hidden">: {r.title}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      )}
    </>
  )
}

function Charts({ progress, target, criteria }: { progress: Progress; target: number | null; criteria: Overview['estimated']['criteria'] }) {
  const labels = weekLabels(progress)
  const note = methodChangeNote(progress)
  const cv = criteriaValues(criteria)
  const m = progress.measured
  return (
    <div className="mt-3">
      <Card title="Charts">
        {progress.window_start && (
          <p className="small text-muted-sm">Your plan shows days from {progress.window_start} onwards, so earlier weeks are left out.</p>
        )}
        <div className="row g-4">
          <div className="col-lg-6">
            <LineChart
              title="Estimated overall band over time"
              kind="Estimated"
              unit="band"
              lines={bandLines(progress)}
              bands
              target={target !== null ? { value: target, label: `Target ${target.toFixed(1)}` } : null}
            />
            {note && <p className="small text-warning-emphasis">{note}</p>}
          </div>
          <div className="col-lg-6">
            <BarChart
              title="Estimated band by criterion, latest mock test"
              kind="Estimated"
              unit="band"
              labels={cv.labels}
              values={cv.values}
              floor={9}
              decimals={1}
              {...(target !== null ? { reference: { value: target, label: `Target ${target.toFixed(1)}` } } : {})}
            />
            <p className="small text-muted-sm">Pronunciation is not assessed yet, so it is not shown.</p>
          </div>
          <div className="col-lg-6">
            <BarChart title="Minutes spoken each week" kind="Measured" unit="minutes" labels={labels} values={m.speaking_minutes} floor={10} decimals={1} />
          </div>
          <div className="col-lg-6">
            <BarChart title="Days practised each week" kind="Measured" unit="days" labels={labels} values={m.practice_days} floor={7} />
          </div>
          <div className="col-lg-6">
            <LineChart title="Speaking speed in mock tests" kind="Measured" unit="words a minute" lines={wpmLine(progress)} decimals={0} />
          </div>
          <div className="col-lg-6">
            <BarChart title="Words in your notebook" kind="Measured" unit="words" labels={labels} values={m.words_in_notebook} floor={10} />
          </div>
        </div>
      </Card>
    </div>
  )
}

function ReportSection() {
  const [kind, setKind] = useState<'weekly' | 'monthly'>('weekly')
  const [anchor, setAnchor] = useState<string | null>(null)
  return (
    <div className="mt-3">
      <Card title="Reports">
        <div className="btn-group mb-3" role="group" aria-label="Report period">
          <button
            type="button"
            className={`btn btn-sm ${kind === 'weekly' ? 'btn-primary' : 'btn-outline-primary'}`}
            aria-pressed={kind === 'weekly'}
            onClick={() => {
              setKind('weekly')
              setAnchor(null)
            }}
          >
            Weekly
          </button>
          <button
            type="button"
            className={`btn btn-sm ${kind === 'monthly' ? 'btn-primary' : 'btn-outline-primary'}`}
            aria-pressed={kind === 'monthly'}
            onClick={() => {
              setKind('monthly')
              setAnchor(null)
            }}
          >
            Monthly
          </button>
        </div>
        {/* A new instance for each period, so each one loads its own report. */}
        <ReportLoader key={`${kind}:${anchor ?? 'now'}`} kind={kind} anchor={anchor} onAnchor={setAnchor} />
      </Card>
    </div>
  )
}

function ReportLoader({ kind, anchor, onAnchor }: { kind: 'weekly' | 'monthly'; anchor: string | null; onAnchor: (a: string) => void }) {
  const report = useAsync(() => fetchReport(kind, anchor))
  return (
    <AsyncView loading={report.loading} error={report.error} onRetry={report.reload} label="Loading the report">
      {report.data && <ReportView report={report.data} onShift={(d) => onAnchor(shiftAnchor(report.data as Report, d))} />}
    </AsyncView>
  )
}

function ReportView({ report, onShift }: { report: Report; onShift: (direction: -1 | 1) => void }) {
  const c = report.measured.current
  const ch = report.measured.change
  return (
    <>
      <div className="d-flex align-items-center gap-2 mb-2">
        <button
          type="button"
          className="btn btn-sm btn-outline-secondary"
          aria-label={`Earlier ${report.kind === 'weekly' ? 'week' : 'month'}`}
          onClick={() => onShift(-1)}
        >
          Earlier
        </button>
        <h3 className="h6 mb-0" aria-live="polite">
          {reportTitle(report)}
        </h3>
        <button
          type="button"
          className="btn btn-sm btn-outline-secondary"
          aria-label={`Later ${report.kind === 'weekly' ? 'week' : 'month'}`}
          onClick={() => onShift(1)}
        >
          Later
        </button>
      </div>
      {report.partial_by_plan && <p className="small text-muted-sm">Your plan does not show all of this period, so these totals are partial.</p>}
      <p className="small text-muted-sm">Measured</p>
      <ul className="mb-3">
        <li>
          Days practised: {c.practice_days} ({describeChange(ch['practice_days'] ?? 0, 'days')})
        </li>
        <li>
          Minutes spoken: {c.speaking_minutes} ({describeChange(ch['speaking_minutes'] ?? 0, 'minutes')})
        </li>
        <li>
          Sessions: {c.sessions}, of which {c.mock_tests} mock tests and {c.tutor_conversations} conversations
        </li>
        <li>
          Words saved: {c.words_added}. Word reviews: {c.word_reviews}
        </li>
        <li>
          Mistakes recorded: {c.mistakes}
          {report.measured.top_mistake ? `. Most common: ${report.measured.top_mistake.label.toLowerCase()} (${report.measured.top_mistake.count})` : ''}
        </li>
      </ul>
      <p className="small text-muted-sm">Estimated. {report.estimated.score_label}</p>
      {report.estimated.mock_tests.length === 0 ? (
        <p className="mb-0">No scored mock test in this period.</p>
      ) : (
        <ul className="mb-0">
          {report.estimated.mock_tests.map((t) => (
            <li key={t.id}>
              {t.date}: overall {formatBand(t.overall)}
              {Object.entries(t.criteria).map(([k, v]) => ` · ${(CRITERION_NAMES[k] ?? k).split(' ')[0]} ${formatBand(v)}`).join('')}
            </li>
          ))}
        </ul>
      )}
      {report.estimated.methods_in_period > 1 && (
        <p className="small text-warning-emphasis mt-2 mb-0">These scores were made by different scoring methods, so they should not be compared with each other.</p>
      )}
    </>
  )
}
