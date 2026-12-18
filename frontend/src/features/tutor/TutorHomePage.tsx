import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { AsyncView, Card, EmptyState, PageHeader } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useAsync } from '../../hooks/useAsync'
import { fetchModes, fetchTutorStatus, listSessions, startSession } from '../../services/tutorApi'
import type { FeedbackMode, ModeId, TutorLevel } from '../../types/tutor'
import { normalizeApiError } from '../../utils/errors'
import { UpgradeLink } from '../../components/UpgradeLink'
import { formatDate } from '../../utils/format'
import { describeMissing, describeSessionState, FEEDBACK_OPTIONS, isOpen, LEVEL_OPTIONS, modeLabel } from '../../utils/tutor'

export function TutorHomePage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const status = useAsync(fetchTutorStatus)
  const modes = useAsync(fetchModes)
  const sessions = useAsync(listSessions)
  const [mode, setMode] = useState<ModeId>('casual')
  const [topic, setTopic] = useState('')
  const [feedback, setFeedback] = useState<FeedbackMode>(user?.preferences.feedback_mode ?? 'natural')
  const [level, setLevel] = useState<TutorLevel | ''>('')
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [overQuota, setOverQuota] = useState(false)
  const [existing, setExisting] = useState<string | null>(null)

  const open = sessions.data?.find(isOpen)
  const unavailable = status.data !== null && !status.data.available
  const emailMissing = user !== null && !user.email_verified

  async function begin(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setProblem(null)
    setOverQuota(false)
    setExisting(null)
    try {
      const created = await startSession({
        mode,
        topic: topic.trim() || null,
        feedback_mode: feedback,
        level: level || null,
      })
      navigate(`/app/tutor/${created.id}`)
    } catch (e) {
      const err = normalizeApiError(e)
      const ids = err.details['session_ids']
      if (err.code === 'too_many_sessions' && Array.isArray(ids) && typeof ids[0] === 'string') setExisting(ids[0])
      setProblem(err.message)
      setOverQuota(err.code === 'quota_exceeded')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader
        title="AI Speaking Tutor"
        subtitle="Talk or type with a tutor that adapts to your level and helps you say more."
      />

      {problem && (
        <Alert kind="danger">
          {problem}{' '}
          {existing && <Link to={`/app/tutor/${existing}`}>Go back to your conversation</Link>}
          {overQuota && <UpgradeLink />}
        </Alert>
      )}

      {open && (
        <Card title="Conversation in progress">
          <p>You have a conversation open. Carry on, or end it to start a new one.</p>
          <Link to={`/app/tutor/${open.id}`} className="btn btn-primary">
            Go back to your conversation
          </Link>
        </Card>
      )}

      {!open && (
        <Card title="Start a conversation">
          <AsyncView loading={status.loading || modes.loading} error={status.error ?? modes.error} onRetry={() => { status.reload(); modes.reload() }} label="Loading the tutor">
            {unavailable && status.data && (
              <Alert kind="warning">
                The tutor is not available yet. It needs {describeMissing(status.data.missing)}, and that is not set up.
              </Alert>
            )}
            {status.data && status.data.available && !status.data.voice_input && (
              <Alert kind="info">Speaking to the tutor is not switched on yet, so you can type your answers.</Alert>
            )}
            {emailMissing && (
              <Alert kind="warning">
                Confirm your email address first. <Link to="/app/settings">Open settings</Link>.
              </Alert>
            )}
            <form onSubmit={(e) => void begin(e)}>
              <fieldset className="mb-3">
                <legend className="h6">What would you like to practise?</legend>
                <div className="row g-2">
                  {modes.data?.map((m) => (
                    <div className="col-sm-6 col-lg-4" key={m.id}>
                      <div className="form-check border rounded p-2 ps-4 h-100">
                        <input
                          className="form-check-input"
                          type="radio"
                          name="mode"
                          id={`mode-${m.id}`}
                          value={m.id}
                          checked={mode === m.id}
                          onChange={() => setMode(m.id)}
                        />
                        <label className="form-check-label" htmlFor={`mode-${m.id}`}>
                          <span className="fw-semibold d-block">{m.label}</span>
                          <span className="small text-muted-sm">{m.description}</span>
                        </label>
                      </div>
                    </div>
                  ))}
                </div>
              </fieldset>

              <div className="mb-3">
                <label htmlFor="tutor-topic" className="form-label">
                  A topic, if you have one (optional)
                </label>
                <input
                  id="tutor-topic"
                  className="form-control"
                  maxLength={120}
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  placeholder="For example: my new job, a trip to Japan"
                />
              </div>

              <fieldset className="mb-3">
                <legend className="h6">How should the tutor correct you?</legend>
                {FEEDBACK_OPTIONS.map((o) => (
                  <div className="form-check" key={o.value}>
                    <input
                      className="form-check-input"
                      type="radio"
                      name="feedback"
                      id={`feedback-${o.value}`}
                      checked={feedback === o.value}
                      onChange={() => setFeedback(o.value)}
                    />
                    <label className="form-check-label" htmlFor={`feedback-${o.value}`}>
                      {o.label}
                      <span className="small text-muted-sm d-block">{o.help}</span>
                    </label>
                  </div>
                ))}
              </fieldset>

              <div className="mb-3">
                <label htmlFor="tutor-level" className="form-label">
                  Level
                </label>
                <select
                  id="tutor-level"
                  className="form-select"
                  value={level}
                  onChange={(e) => setLevel(e.target.value as TutorLevel | '')}
                >
                  {LEVEL_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </div>

              <button type="submit" className="btn btn-primary btn-lg" disabled={busy || unavailable || emailMissing}>
                {busy ? 'Starting…' : 'Start the conversation'}
              </button>
              <p className="small text-muted-sm mt-2 mb-0">
                Speaking uses your daily speaking minutes. Typing uses your daily AI text checks. The tutor is an AI and can
                make mistakes.
              </p>
            </form>
          </AsyncView>
        </Card>
      )}

      <div className="mt-3">
        <Card title="Your conversations">
          <AsyncView loading={sessions.loading} error={sessions.error} onRetry={sessions.reload} label="Loading your conversations">
            {sessions.data && sessions.data.length === 0 && (
              <EmptyState title="No conversations yet">Your first one will appear here.</EmptyState>
            )}
            {sessions.data && sessions.data.length > 0 && (
              <div className="table-responsive">
                <table className="table align-middle mb-0">
                  <caption className="visually-hidden">Your tutor conversations, newest first</caption>
                  <thead>
                    <tr>
                      <th scope="col">Date</th>
                      <th scope="col">Type</th>
                      <th scope="col">Status</th>
                      <th scope="col">
                        <span className="visually-hidden">Open</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {sessions.data.map((s) => (
                      <tr key={s.id}>
                        <td>{formatDate(s.started_at)}</td>
                        <td>
                          {modeLabel(modes.data ?? [], s.mode)}
                          {s.topic && <div className="small text-muted-sm">{s.topic}</div>}
                        </td>
                        <td>{describeSessionState(s)}</td>
                        <td className="text-end">
                          <Link to={`/app/tutor/${s.id}`}>
                            {isOpen(s) ? 'Continue' : 'Open'}
                            <span className="visually-hidden"> conversation from {formatDate(s.started_at)}</span>
                          </Link>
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
    </>
  )
}
