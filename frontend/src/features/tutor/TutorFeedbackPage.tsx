import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { Card, ErrorState, PageHeader } from '../../components/ui'
import { getFeedback } from '../../services/tutorApi'
import type { TutorReportResponse } from '../../types/tutor'
import { normalizeApiError } from '../../utils/errors'
import { IssueTable, Waiting } from '../ielts/ReportParts'

const POLL_MS = 3000
const GIVE_UP_AFTER_MS = 10 * 60 * 1000

function useFeedback(sessionId: string) {
  const [data, setData] = useState<TutorReportResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [timedOut, setTimedOut] = useState(false)
  const alive = useRef(true)
  const startedAt = useRef(Date.now())

  const load = useCallback(async () => {
    try {
      const next = await getFeedback(sessionId)
      if (!alive.current) return
      setData(next)
      setError(null)
    } catch (e) {
      if (alive.current) setError(normalizeApiError(e).message)
    }
  }, [sessionId])

  useEffect(() => {
    alive.current = true
    startedAt.current = Date.now()
    void load()
    return () => {
      alive.current = false
    }
  }, [load])

  const waiting = data !== null && (data.status === 'pending' || data.status === 'processing')
  useEffect(() => {
    if (!waiting) return
    const timer = setInterval(() => {
      if (Date.now() - startedAt.current > GIVE_UP_AFTER_MS) {
        setTimedOut(true)
        clearInterval(timer)
        return
      }
      void load()
    }, POLL_MS)
    return () => clearInterval(timer)
  }, [waiting, load])

  return { data, error, timedOut, reload: load }
}

export function TutorFeedbackPage() {
  const { sessionId = '' } = useParams()
  const { data, error, timedOut, reload } = useFeedback(sessionId)

  const back = (
    <>
      <Link to={`/app/tutor/${sessionId}`} className="btn btn-outline-secondary">
        Read the conversation
      </Link>
      <Link to="/app/tutor" className="btn btn-outline-primary">
        Back to the tutor
      </Link>
    </>
  )

  if (!data) {
    return (
      <>
        <PageHeader title="Your feedback" />
        {error ? <ErrorState message={error} onRetry={() => void reload()} /> : <Waiting message="Loading your feedback" />}
      </>
    )
  }

  if (data.status === 'failed' || data.status === 'none') {
    return (
      <>
        <PageHeader title="Your feedback" actions={back} />
        <Alert kind={data.status === 'none' ? 'info' : 'danger'}>
          {data.error?.message ?? 'There is no written feedback for this conversation.'}
        </Alert>
      </>
    )
  }

  if (data.status !== 'ready' || !data.report) {
    return (
      <>
        <PageHeader title="Your feedback" actions={back} />
        <Card>
          <Waiting message="Preparing your feedback" />
          {timedOut && (
            <Alert kind="warning">
              This is taking longer than expected. Your conversation is saved.{' '}
              <button type="button" className="btn btn-link p-0" onClick={() => void reload()}>
                Check again
              </button>
              .
            </Alert>
          )}
        </Card>
      </>
    )
  }

  const r = data.report
  return (
    <>
      <PageHeader title="Your feedback" subtitle="What to keep doing and what to work on next." actions={back} />
      <Alert kind="info">{r.disclaimer}</Alert>

      <Card title="How it went">
        <p>{r.summary}</p>
        <p className="mb-0 fw-semibold">{r.encouragement}</p>
      </Card>

      <div className="mt-3">
        <Card title="What you did well">
          <ul className="mb-0">
            {r.strengths.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="mt-3">
        <Card title="Mistakes to fix">
          <IssueTable caption="Mistakes from your conversation, with corrections" issues={r.recurring_errors} />
        </Card>
      </div>

      <div className="mt-3">
        <Card title="Better words">
          <IssueTable caption="Vocabulary suggestions from your conversation" issues={r.vocabulary_suggestions} />
        </Card>
      </div>

      {r.useful_phrases.length > 0 && (
        <div className="mt-3">
          <Card title="Phrases to try next time">
            <ul className="mb-0">
              {r.useful_phrases.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          </Card>
        </div>
      )}

      <div className="mt-3">
        <Card title="Your next three steps">
          <ol className="mb-0">
            {r.next_steps.map((s) => (
              <li key={s.title} className="mb-2">
                <strong>{s.title}</strong>
                <div className="small text-muted-sm">{s.how_to_practise}</div>
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </>
  )
}
