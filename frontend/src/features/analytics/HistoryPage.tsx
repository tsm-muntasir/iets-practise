import { useState } from 'react'
import { Link } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { AsyncView, Card, EmptyState, PageHeader } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { fetchComparison, fetchHistory } from '../../services/analyticsApi'
import type { Comparison, HistoryItem } from '../../types/analytics'
import { CRITERION_NAMES } from '../../utils/analytics'
import { normalizeApiError } from '../../utils/errors'
import { formatBand } from '../../utils/ielts'
import { modeLabel } from '../../utils/tutor'

const PAGE = 20

export function HistoryPage() {
  const [kind, setKind] = useState<string | null>(null)
  const [offset, setOffset] = useState(0)
  return (
    <>
      <PageHeader title="Practice History" subtitle="Every finished mock test and tutor conversation." actions={<Link to="/app/analytics" className="btn btn-outline-primary">Progress analytics</Link>} />
      <div className="mb-3">
        <label htmlFor="history-kind" className="form-label me-2">
          Show
        </label>
        <select
          id="history-kind"
          className="form-select d-inline-block w-auto"
          value={kind ?? ''}
          onChange={(e) => {
            setKind(e.target.value || null)
            setOffset(0)
          }}
        >
          <option value="">Everything</option>
          <option value="ielts_mock">Mock tests</option>
          <option value="tutor">Tutor conversations</option>
        </select>
      </div>
      <HistoryList key={`${kind ?? 'all'}:${offset}`} kind={kind} offset={offset} onPage={setOffset} />
    </>
  )
}

function HistoryList({ kind, offset, onPage }: { kind: string | null; offset: number; onPage: (o: number) => void }) {
  const history = useAsync(() => fetchHistory(kind, offset, PAGE))
  const [picked, setPicked] = useState<string[]>([])
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  function toggle(testId: string) {
    setComparison(null)
    setPicked((p) => (p.includes(testId) ? p.filter((x) => x !== testId) : p.length >= 2 ? [p[1] as string, testId] : [...p, testId]))
  }

  async function compare() {
    setProblem(null)
    try {
      const [a, b] = picked
      if (a && b) setComparison(await fetchComparison(a, b))
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    }
  }

  const data = history.data
  return (
    <AsyncView loading={history.loading} error={history.error} onRetry={history.reload} label="Loading your history">
      {data && (
        <>
          {data.history_days !== null && (
            <Alert kind="info">Your plan shows the last {data.history_days} days. Older sessions are kept and are not listed here.</Alert>
          )}
          {data.items.length === 0 ? (
            <Card>
              <EmptyState title="Nothing here yet">Finished mock tests and conversations will be listed here.</EmptyState>
            </Card>
          ) : (
            <Card>
              <div className="table-responsive">
                <table className="table align-middle mb-0">
                  <caption className="visually-hidden">Your practice sessions, newest first</caption>
                  <thead>
                    <tr>
                      <th scope="col">
                        <span className="visually-hidden">Compare</span>
                      </th>
                      <th scope="col">Date</th>
                      <th scope="col">What</th>
                      <th scope="col">Minutes spoken</th>
                      <th scope="col">Estimated band</th>
                      <th scope="col">
                        <span className="visually-hidden">Open</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((i) => (
                      <HistoryRow key={i.session_id} item={i} picked={i.test_id !== null && picked.includes(i.test_id)} onToggle={toggle} />
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mt-3">
                <div className="d-flex gap-2">
                  <button type="button" className="btn btn-sm btn-outline-secondary" disabled={offset === 0} onClick={() => onPage(Math.max(0, offset - PAGE))}>
                    Newer
                  </button>
                  <button type="button" className="btn btn-sm btn-outline-secondary" disabled={offset + PAGE >= data.total} onClick={() => onPage(offset + PAGE)}>
                    Older
                  </button>
                  <span className="small text-muted-sm align-self-center">
                    {offset + 1} to {Math.min(offset + PAGE, data.total)} of {data.total}
                  </span>
                </div>
                <button type="button" className="btn btn-primary" disabled={picked.length !== 2} onClick={() => void compare()}>
                  Compare the two selected tests
                </button>
              </div>
              <p className="small text-muted-sm mt-2 mb-0">{data.score_label} Select two mock tests to compare them.</p>
            </Card>
          )}
          {problem && (
            <div className="mt-3">
              <Alert kind="danger">{problem}</Alert>
            </div>
          )}
          {comparison && <ComparisonView c={comparison} />}
        </>
      )}
    </AsyncView>
  )
}

function HistoryRow({ item, picked, onToggle }: { item: HistoryItem; picked: boolean; onToggle: (testId: string) => void }) {
  const mock = item.kind === 'ielts_mock'
  const minutes = item.speaking_seconds === null ? '' : (item.speaking_seconds / 60).toFixed(1)
  const label = mock ? 'Mock test' : `Conversation${item.mode ? `: ${modeLabel([], item.mode).replace('_', ' ')}` : ''}`
  return (
    <tr>
      <td>
        {mock && item.test_id && item.estimated_band !== null && (
          <input
            type="checkbox"
            className="form-check-input"
            checked={picked}
            onChange={() => onToggle(item.test_id as string)}
            aria-label={`Select the mock test from ${item.date} to compare`}
          />
        )}
      </td>
      <td>{item.date}</td>
      <td>
        {label}
        {item.topic && <div className="small text-muted-sm">{item.topic}</div>}
      </td>
      <td>{minutes}</td>
      <td>{mock ? (item.estimated_band !== null ? formatBand(item.estimated_band) : <span className="text-muted-sm">No report</span>) : ''}</td>
      <td className="text-end">
        {mock && item.test_id && item.report_status === 'ready' && (
          <Link to={`/app/ielts/${item.test_id}/report`}>
            Open report<span className="visually-hidden"> from {item.date}</span>
          </Link>
        )}
        {!mock && item.tutor_session_id && (
          <Link to={`/app/tutor/${item.tutor_session_id}`}>
            Open<span className="visually-hidden"> conversation from {item.date}</span>
          </Link>
        )}
      </td>
    </tr>
  )
}

function ComparisonView({ c }: { c: Comparison }) {
  const signed = (v: number | null, unit = '') => (v === null ? 'not available' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v)}${unit}`)
  return (
    <div className="mt-3">
      <Card title="Comparison">
        <p className="small fw-semibold">{c.score_label}</p>
        <p>
          {c.older.date} → {c.newer.date}
        </p>
        <h3 className="h6">Estimated bands</h3>
        {c.estimated.comparable ? (
          <table className="table table-sm">
            <caption className="visually-hidden">Estimated band change between the two tests</caption>
            <thead>
              <tr>
                <th scope="col">Criterion</th>
                <th scope="col">Earlier</th>
                <th scope="col">Later</th>
                <th scope="col">Change</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">Overall</th>
                <td>{formatBand(c.older.overall)}</td>
                <td>{formatBand(c.newer.overall)}</td>
                <td>{signed(c.estimated.overall_change)}</td>
              </tr>
              {Object.entries(c.estimated.criteria_change).map(([k, v]) => (
                <tr key={k}>
                  <th scope="row">{CRITERION_NAMES[k] ?? k}</th>
                  <td>{formatBand(c.older.criteria[k as keyof typeof c.older.criteria] ?? null)}</td>
                  <td>{formatBand(c.newer.criteria[k as keyof typeof c.newer.criteria] ?? null)}</td>
                  <td>{signed(v)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <Alert kind="warning">{c.estimated.reason}</Alert>
        )}
        <h3 className="h6">Measured</h3>
        <ul className="mb-0">
          <li>Speaking speed: {signed(c.measured_change['words_per_minute'] ?? null, ' words a minute')}</li>
          <li>Fillers per 100 words: {signed(c.measured_change['fillers_per_100_words'] ?? null)}</li>
          <li>Words spoken: {signed(c.measured_change['word_count'] ?? null)}</li>
        </ul>
      </Card>
    </div>
  )
}
