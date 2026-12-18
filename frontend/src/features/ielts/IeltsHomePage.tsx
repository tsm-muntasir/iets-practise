import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { AsyncView, Card, ConfirmDialog, EmptyState, PageHeader } from '../../components/ui'
import { SCORE_DISCLAIMER } from '../../content/marketing'
import { useAuth } from '../../context/AuthContext'
import { browserCapability, useRecorder } from '../../hooks/useRecorder'
import { useAsync } from '../../hooks/useAsync'
import { fetchExamStatus, listTests, startTest } from '../../services/ieltsApi'
import { fetchAllowances } from '../../services/usersApi'
import { normalizeApiError } from '../../utils/errors'
import { UpgradeLink } from '../../components/UpgradeLink'
import { formatDate } from '../../utils/format'
import { describeMissing, describeTestState, formatBand, isActive } from '../../utils/ielts'
import { MicMeter } from './MicMeter'

export function IeltsHomePage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const status = useAsync(fetchExamStatus)
  const tests = useAsync(listTests)
  const allowances = useAsync(fetchAllowances)
  const recorder = useRecorder()
  const [confirming, setConfirming] = useState(false)
  const [starting, setStarting] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [overQuota, setOverQuota] = useState(false)
  const capability = browserCapability()

  const mock = allowances.data?.find((a) => a.feature === 'mock_tests')
  const active = tests.data?.find((t) => isActive(t.phase))
  const unavailable = status.data !== null && !status.data.available
  const noneLeft = mock !== undefined && mock.remaining <= 0 && !active
  const emailMissing = user !== null && !user.email_verified

  async function begin() {
    setStarting(true)
    setProblem(null)
    setOverQuota(false)
    try {
      const view = await startTest(user?.profile.ielts_module ?? 'academic', null)
      recorder.release()
      navigate(`/app/ielts/${view.id}`)
    } catch (e) {
      const err = normalizeApiError(e)
      const existing = err.details['test_id']
      if (err.code === 'test_in_progress' && typeof existing === 'string') {
        navigate(`/app/ielts/${existing}`)
        return
      }
      setProblem(err.message)
      setOverQuota(err.code === 'quota_exceeded')
      setConfirming(false)
      allowances.reload()
    } finally {
      setStarting(false)
    }
  }

  return (
    <>
      <PageHeader
        title="IELTS Mock Test"
        subtitle="A three-part Speaking practice test with a timed cue card. Your answers are recorded, transcribed and scored."
      />
      <Alert kind="info">{SCORE_DISCLAIMER}</Alert>

      {problem && (
        <Alert kind="danger">
          {problem} {overQuota && <UpgradeLink />}
        </Alert>
      )}

      {active && (
        <Card title="Test in progress">
          <p>You have a test running. Its clock keeps running on our server, whether or not this page is open.</p>
          <Link to={`/app/ielts/${active.id}`} className="btn btn-primary">
            Go back to your test
          </Link>
        </Card>
      )}

      {!active && (
        <Card title="Before you start">
          <AsyncView loading={status.loading} error={status.error} onRetry={status.reload} label="Checking availability">
            {unavailable && status.data && (
              <Alert kind="warning">
                The mock test is not available yet. It needs {describeMissing(status.data.missing)}, and that is not set up.
                Nothing will be charged to your allowance.
              </Alert>
            )}
          </AsyncView>
          {emailMissing && (
            <Alert kind="warning">
              Confirm your email address first. <Link to="/app/settings">Open settings</Link>.
            </Alert>
          )}
          <ul>
            <li>It takes up to about 20 minutes: eight Part 1 questions, one Part 2 talk with a minute to prepare, and five Part 3 questions.</li>
            <li>Find a quiet place. Use a headset if you can.</li>
            <li>The clock runs on our server and you cannot pause it. A question you do not answer in time is skipped.</li>
            <li>It uses one mock test from your allowance. If we cannot make your report, it is given back.</li>
            <li>Pronunciation is not scored yet. Your overall estimate uses the other three criteria.</li>
          </ul>

          <h3 className="h6">Check your microphone</h3>
          {!capability.ok && capability.error ? (
            <Alert kind="danger">
              <strong>{capability.error.title}.</strong> {capability.error.help}
            </Alert>
          ) : (
            <>
              <button
                type="button"
                className="btn btn-outline-primary"
                onClick={() => void recorder.prepare()}
                disabled={recorder.status === 'requesting'}
              >
                {recorder.stream ? 'Microphone is on' : 'Test my microphone'}
              </button>
              {recorder.error && (
                <div className="mt-2">
                  <Alert kind="danger">
                    <strong>{recorder.error.title}.</strong> {recorder.error.help}
                  </Alert>
                </div>
              )}
              {recorder.stream && (
                <div className="mt-2">
                  <MicMeter stream={recorder.stream} />
                </div>
              )}
            </>
          )}

          <div className="mt-4">
            {mock && (
              <p className="small text-muted-sm mb-2">
                {mock.remaining <= 0
                  ? 'You have no mock tests left in this period.'
                  : `${mock.remaining} of ${mock.limit} mock tests left in this period.`}
              </p>
            )}
            <button
              type="button"
              className="btn btn-primary btn-lg"
              disabled={unavailable || status.loading || noneLeft || !capability.ok || emailMissing || starting}
              onClick={() => setConfirming(true)}
            >
              Start the mock test
            </button>
          </div>
        </Card>
      )}

      <div className="mt-3">
        <Card title="Your tests">
          <AsyncView loading={tests.loading} error={tests.error} onRetry={tests.reload} label="Loading your tests">
            {tests.data && tests.data.length === 0 && (
              <EmptyState title="No tests yet">Your first report will appear here.</EmptyState>
            )}
            {tests.data && tests.data.length > 0 && (
              <div className="table-responsive">
                <table className="table align-middle mb-0">
                  <caption className="visually-hidden">Your mock tests, newest first</caption>
                  <thead>
                    <tr>
                      <th scope="col">Date</th>
                      <th scope="col">Status</th>
                      <th scope="col">Estimated overall band</th>
                      <th scope="col">
                        <span className="visually-hidden">Open</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {tests.data.map((t) => (
                      <tr key={t.id}>
                        <td>{formatDate(t.started_at)}</td>
                        <td>{describeTestState(t)}</td>
                        <td>
                          {t.overall_band === null ? (
                            <span className="text-muted-sm">Not scored</span>
                          ) : (
                            <>
                              <strong>{formatBand(t.overall_band)}</strong>
                              <div className="small text-muted-sm">{t.score_label}</div>
                            </>
                          )}
                        </td>
                        <td className="text-end">
                          {isActive(t.phase) ? (
                            <Link to={`/app/ielts/${t.id}`}>Continue</Link>
                          ) : t.phase !== 'abandoned' ? (
                            <Link to={`/app/ielts/${t.id}/report`}>
                              Open report<span className="visually-hidden"> from {formatDate(t.started_at)}</span>
                            </Link>
                          ) : null}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </AsyncView>
        </Card>
      </div>

      <ConfirmDialog
        open={confirming}
        title="Start the mock test?"
        confirmLabel="Start now"
        busy={starting}
        onConfirm={() => void begin()}
        onCancel={() => setConfirming(false)}
      >
        <p>The first question appears straight away and the clock starts. You cannot pause the test.</p>
        <p className="mb-0">This uses one mock test from your allowance.</p>
      </ConfirmDialog>
    </>
  )
}
