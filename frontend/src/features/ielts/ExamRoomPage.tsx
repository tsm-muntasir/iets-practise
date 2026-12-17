import { type RefObject, useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { Alert, Spinner } from '../../components/feedback'
import { Card, ConfirmDialog, ErrorState } from '../../components/ui'
import { useSecondsLeft } from '../../hooks/useClock'
import { type RecordedAudio, useRecorder } from '../../hooks/useRecorder'
import { beginSpeaking, leaveTest, uploadAnswer } from '../../services/ieltsApi'
import type { MockTestView } from '../../types/ielts'
import { normalizeApiError } from '../../utils/errors'
import { isFinished, overallProgress, phaseTitle } from '../../utils/ielts'
import { Countdown } from './Countdown'
import { MicMeter } from './MicMeter'
import { NotesPad } from './NotesPad'
import { useExamSession } from './useExamSession'

type Answering =
  | { kind: 'waiting' }
  | { kind: 'recording'; seq: number }
  | { kind: 'uploading' }
  | { kind: 'failed'; seq: number; audio: RecordedAudio; message: string }

/** Codes that mean the server has already moved on from this question. */
const MOVED_ON = new Set(['too_late', 'wrong_turn', 'already_answered', 'no_open_question', 'wrong_phase'])

export function ExamRoomPage() {
  const { testId = '' } = useParams()
  const navigate = useNavigate()
  const { view, error, offsetMs, accept, refresh } = useExamSession(testId)
  const recorder = useRecorder()
  const [answering, setAnswering] = useState<Answering>({ kind: 'waiting' })
  const [notice, setNotice] = useState<string | null>(null)
  const [leaving, setLeaving] = useState(false)
  const [confirmLeave, setConfirmLeave] = useState(false)
  const [busy, setBusy] = useState(false)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const secondsLeft = useSecondsLeft(view?.phase_deadline_at ?? null, offsetMs)
  const seq = view?.question?.seq ?? null
  const prepare = recorder.prepare
  const stopRecorder = recorder.stop
  const finishing = useRef(false)

  // Ask for the microphone as soon as the room opens. The browser remembers a permission given earlier.
  useEffect(() => {
    void prepare()
  }, [prepare])

  // A new question: start fresh, and move focus to it so a screen reader reads it. A recording still
  // running belongs to a question the server has already closed, so it is dropped.
  useEffect(() => {
    void stopRecorder()
    setAnswering((a) => (a.kind === 'uploading' ? a : { kind: 'waiting' }))
    headingRef.current?.focus()
  }, [seq, view?.phase, stopRecorder])

  // The test is over: go to the report.
  useEffect(() => {
    if (view && isFinished(view.phase) && view.phase !== 'abandoned') {
      navigate(`/app/ielts/${view.id}/report`, { replace: true })
    }
  }, [view, navigate])

  // When a clock runs out the server moves the test on by itself. Ask for the new state shortly after.
  const refreshRef = useRef(refresh)
  refreshRef.current = refresh
  const expiredAt = secondsLeft === 0 ? (view?.phase_deadline_at ?? null) : null
  useEffect(() => {
    if (expiredAt === null || answering.kind === 'recording' || answering.kind === 'uploading') return
    const first = setTimeout(() => void refreshRef.current(), 800)
    const again = setInterval(() => void refreshRef.current(), 4000)
    return () => {
      clearTimeout(first)
      clearInterval(again)
    }
  }, [expiredAt, answering.kind])

  const send = useCallback(
    async (questionSeq: number, audio: RecordedAudio) => {
      setAnswering({ kind: 'uploading' })
      setNotice(null)
      try {
        accept(await uploadAnswer(testId, questionSeq, audio.blob))
        setAnswering({ kind: 'waiting' })
      } catch (e) {
        const err = normalizeApiError(e)
        if (MOVED_ON.has(err.code)) {
          setNotice(
            err.code === 'too_late'
              ? 'Time ran out for that question, so the test moved on without your answer.'
              : 'That question had already moved on.',
          )
          setAnswering({ kind: 'waiting' })
          await refresh()
        } else if (err.code === 'audio_too_short' || err.code === 'audio_empty') {
          setNotice('That recording was too short to use. You can record the answer again if there is time left.')
          setAnswering({ kind: 'waiting' })
        } else {
          setAnswering({ kind: 'failed', seq: questionSeq, audio, message: err.message })
        }
      }
    },
    [accept, refresh, testId],
  )

  const finish = useCallback(async () => {
    if (answering.kind !== 'recording' || finishing.current) return
    finishing.current = true
    try {
      const questionSeq = answering.seq
      const audio = await stopRecorder()
      if (!audio) {
        setAnswering({ kind: 'waiting' })
        return
      }
      await send(questionSeq, audio)
    } finally {
      finishing.current = false
    }
  }, [answering, stopRecorder, send])

  // Time is up while recording: send what there is.
  useEffect(() => {
    if (answering.kind === 'recording' && secondsLeft === 0) void finish()
  }, [answering.kind, secondsLeft, finish])

  async function startAnswer() {
    if (seq === null) return
    setNotice(null)
    if (await recorder.start()) setAnswering({ kind: 'recording', seq })
  }

  async function startSpeakingEarly() {
    setBusy(true)
    try {
      accept(await beginSpeaking(testId))
    } catch (e) {
      setNotice(normalizeApiError(e).message)
      await refresh()
    } finally {
      setBusy(false)
    }
  }

  async function leave() {
    setLeaving(true)
    try {
      if (recorder.status === 'recording') await recorder.stop()
      recorder.release()
      accept(await leaveTest(testId))
    } catch (e) {
      setNotice(normalizeApiError(e).message)
    } finally {
      setLeaving(false)
      setConfirmLeave(false)
    }
  }

  if (!view) {
    return error ? <ErrorState message={error} onRetry={() => void refresh()} /> : <Spinner label="Opening your test" />
  }

  if (view.phase === 'abandoned') {
    return (
      <Card title="Test ended">
        <p>This test has ended, so there is no report. It was not given back to your allowance.</p>
        <Link to="/app/ielts" className="btn btn-primary">
          Back to the mock test
        </Link>
      </Card>
    )
  }
  if (isFinished(view.phase)) return <Spinner label="Opening your report" />

  return (
    <div className="exam-room">
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
        <p className="mb-0 fw-semibold" data-testid="exam-phase">
          {phaseTitle(view)}
        </p>
        <button type="button" className="btn btn-sm btn-outline-secondary" onClick={() => setConfirmLeave(true)}>
          Leave the test
        </button>
      </div>
      <div
        className="progress mb-3"
        role="progressbar"
        aria-label="Progress through the test"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={overallProgress(view)}
      >
        <div className="progress-bar" style={{ width: `${overallProgress(view)}%` }} />
      </div>

      {notice && <Alert kind="warning">{notice}</Alert>}
      {error && <Alert kind="warning">We could not reach the server just now. The clock is still running there. {error}</Alert>}
      {recorder.error && (
        <Alert kind="danger">
          <strong>{recorder.error.title}.</strong> {recorder.error.help}{' '}
          <button type="button" className="btn btn-sm btn-outline-danger ms-1" onClick={() => void recorder.prepare()}>
            Try the microphone again
          </button>
          <div className="small mt-1">The clock keeps running while you fix this.</div>
        </Alert>
      )}

      {view.phase === 'part2_prep' ? (
        <PrepPanel view={view} secondsLeft={secondsLeft} busy={busy} onStart={startSpeakingEarly} headingRef={headingRef} />
      ) : (
        <Card>
          <div className="d-flex flex-wrap justify-content-between gap-3 align-items-start">
            <div className="flex-grow-1">
              <h1 className="h4 exam-question" tabIndex={-1} ref={headingRef}>
                {view.question?.text}
              </h1>
              {view.phase === 'part2_speaking' && view.cue_card && <CueCardView card={view.cue_card} />}
            </div>
            <Countdown secondsLeft={secondsLeft} label="Time left for this answer" />
          </div>

          <div className="mt-3">
            {answering.kind === 'waiting' && (
              <>
                <button
                  type="button"
                  className="btn btn-primary btn-lg"
                  onClick={() => void startAnswer()}
                  disabled={recorder.status === 'requesting' || (secondsLeft !== null && secondsLeft === 0)}
                >
                  Start answering
                </button>
                <p className="small text-muted-sm mt-2 mb-0">
                  The clock for this question is already running. Press the button and speak.
                </p>
              </>
            )}
            {answering.kind === 'recording' && (
              <>
                <div className="d-flex align-items-center gap-3 flex-wrap">
                  <span className="recording-dot" aria-hidden="true" />
                  <span className="fw-semibold" role="status">
                    Recording
                  </span>
                  <button type="button" className="btn btn-success btn-lg" onClick={() => void finish()}>
                    I have finished my answer
                  </button>
                </div>
                <div className="mt-2">
                  <MicMeter stream={recorder.stream} />
                </div>
              </>
            )}
            {answering.kind === 'uploading' && <Spinner label="Sending your answer" />}
            {answering.kind === 'failed' && (
              <Alert kind="danger">
                Your answer was recorded but could not be sent. {answering.message}{' '}
                <button
                  type="button"
                  className="btn btn-sm btn-outline-danger ms-1"
                  onClick={() => void send(answering.seq, answering.audio)}
                >
                  Send it again
                </button>
                <div className="small mt-1">It can be sent until the time for this question, plus a short grace period, has passed.</div>
              </Alert>
            )}
          </div>
        </Card>
      )}

      <ConfirmDialog
        open={confirmLeave}
        title="Leave the test?"
        confirmLabel="Leave the test"
        danger
        busy={leaving}
        onConfirm={() => void leave()}
        onCancel={() => setConfirmLeave(false)}
      >
        <p>You will not get a report, and this test will not be given back to your allowance.</p>
      </ConfirmDialog>
    </div>
  )
}

function CueCardView({ card }: { card: NonNullable<MockTestView['cue_card']> }) {
  return (
    <div className="cue-card" aria-label="Your Part 2 task">
      <p className="fw-semibold mb-1">{card.prompt}</p>
      <p className="mb-1 small">You should say:</p>
      <ul className="mb-1">
        {card.bullet_points.map((b) => (
          <li key={b}>{b}</li>
        ))}
      </ul>
      <p className="mb-0">{card.closing_prompt}</p>
    </div>
  )
}

function PrepPanel({
  view,
  secondsLeft,
  busy,
  onStart,
  headingRef,
}: {
  view: MockTestView
  secondsLeft: number | null
  busy: boolean
  onStart: () => void
  headingRef: RefObject<HTMLHeadingElement>
}) {
  return (
    <Card>
      <div className="d-flex flex-wrap justify-content-between gap-3 align-items-start">
        <div className="flex-grow-1">
          <h1 className="h4" tabIndex={-1} ref={headingRef}>
            Part 2: prepare your talk
          </h1>
          <p className="text-muted-sm">
            Read the task and make notes. When the time ends, or when you press the button, you speak for up to two minutes.
          </p>
          {view.cue_card && <CueCardView card={view.cue_card} />}
        </div>
        <Countdown secondsLeft={secondsLeft} label="Preparation time left" />
      </div>
      <div className="mt-3">
        <NotesPad testId={view.id} initial={view.notes} />
      </div>
      <div className="mt-3">
        <button type="button" className="btn btn-primary btn-lg" onClick={onStart} disabled={busy}>
          I am ready, start speaking
        </button>
      </div>
    </Card>
  )
}
