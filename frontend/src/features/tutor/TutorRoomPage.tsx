import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { Alert, Spinner } from '../../components/feedback'
import { Card, ConfirmDialog, ErrorState, PageHeader } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { browserCapability, useRecorder } from '../../hooks/useRecorder'
import { deleteSession, endSession, fetchModes, fetchSpeech, fetchTutorStatus, getSession, sendAudio, sendText } from '../../services/tutorApi'
import type { TurnResult, TutorMessage, TutorSession } from '../../types/tutor'
import { normalizeApiError } from '../../utils/errors'
import { describeTurnsLeft, MAX_SPOKEN_SECONDS, modeLabel } from '../../utils/tutor'
import { MicMeter } from '../ielts/MicMeter'

function explain(e: unknown): string {
  const err = normalizeApiError(e)
  if (err.code === 'no_speech') return 'We could not hear anything. Check your microphone and try again.'
  if (err.code === 'audio_too_short') return 'That was too short. Try again and say a little more.'
  return err.message
}

export function TutorRoomPage() {
  const { sessionId = '' } = useParams()
  const navigate = useNavigate()
  const status = useAsync(fetchTutorStatus)
  const modes = useAsync(fetchModes)
  const recorder = useRecorder()
  const [session, setSession] = useState<TutorSession | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState<'text' | 'voice' | null>(null)
  const [recording, setRecording] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [readAloud, setReadAloud] = useState(true)
  const [playing, setPlaying] = useState<number | null>(null)
  const [voiceProblem, setVoiceProblem] = useState<string | null>(null)
  const [confirmEnd, setConfirmEnd] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [busy, setBusy] = useState(false)
  const endRef = useRef<HTMLLIElement>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const canRecord = browserCapability().ok

  const load = useCallback(async () => {
    try {
      setSession(await getSession(sessionId))
      setLoadError(null)
    } catch (e) {
      setLoadError(normalizeApiError(e).message)
    }
  }, [sessionId])

  useEffect(() => {
    void load()
  }, [load])

  const count = session?.messages.length ?? 0
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'end' })
  }, [count])

  useEffect(
    () => () => {
      audioRef.current?.pause()
    },
    [],
  )

  const voiceOut = status.data?.voice_output ?? false
  const voiceIn = (status.data?.voice_input ?? false) && canRecord

  const play = useCallback(
    async (seq: number) => {
      setVoiceProblem(null)
      audioRef.current?.pause()
      setPlaying(seq)
      try {
        const url = URL.createObjectURL(await fetchSpeech(sessionId, seq))
        const audio = new Audio(url)
        audioRef.current = audio
        audio.onended = () => {
          setPlaying(null)
          URL.revokeObjectURL(url)
        }
        await audio.play()
      } catch (e) {
        setPlaying(null)
        const err = normalizeApiError(e)
        setVoiceProblem(
          err.status === 503 || err.status === 0
            ? 'The tutor’s voice is not available right now. You can read the reply instead.'
            : err.message,
        )
      }
    },
    [sessionId],
  )

  const absorb = useCallback(
    (result: TurnResult) => {
      setSession((current) =>
        current
          ? {
              ...current,
              user_turns: current.user_turns + 1,
              turns_left: result.turns_left,
              messages: [...current.messages, result.user_message, result.reply],
            }
          : current,
      )
      if (readAloud && voiceOut) void play(result.reply.seq)
    },
    [play, readAloud, voiceOut],
  )

  async function submitText(event: FormEvent) {
    event.preventDefault()
    const text = draft.trim()
    if (!text || sending) return
    setSending('text')
    setNotice(null)
    try {
      absorb(await sendText(sessionId, text))
      setDraft('')
    } catch (e) {
      setNotice(explain(e))
    } finally {
      setSending(null)
    }
  }

  async function startRecording() {
    setNotice(null)
    if (await recorder.start()) setRecording(true)
  }

  const stopRecorder = recorder.stop
  const stopAndSend = useCallback(async () => {
    setRecording(false)
    const audio = await stopRecorder()
    if (!audio) return
    setSending('voice')
    try {
      absorb(await sendAudio(sessionId, audio.blob))
    } catch (e) {
      setNotice(explain(e))
    } finally {
      setSending(null)
    }
  }, [stopRecorder, absorb, sessionId])

  // A spoken answer is limited, so the recorder stops and sends by itself at the limit.
  useEffect(() => {
    if (!recording) return
    const timer = setTimeout(() => void stopAndSend(), MAX_SPOKEN_SECONDS * 1000 - 500)
    return () => clearTimeout(timer)
  }, [recording, stopAndSend])

  async function finish() {
    setBusy(true)
    try {
      if (recording) await recorder.stop()
      recorder.release()
      const ended = await endSession(sessionId)
      setConfirmEnd(false)
      setSession(ended)
      if (ended.report_status !== 'none') navigate(`/app/tutor/${sessionId}/feedback`)
    } catch (e) {
      setNotice(explain(e))
      setConfirmEnd(false)
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    setBusy(true)
    try {
      await deleteSession(sessionId)
      navigate('/app/tutor', { replace: true })
    } catch (e) {
      setNotice(explain(e))
      setConfirmDelete(false)
      setBusy(false)
    }
  }

  if (!session) {
    return loadError ? <ErrorState message={loadError} onRetry={() => void load()} /> : <Spinner label="Opening the conversation" />
  }

  const open = session.status === 'active'
  const limitNote = describeTurnsLeft(session.turns_left)

  return (
    <>
      <PageHeader
        title={modeLabel(modes.data ?? [], session.mode)}
        subtitle={`${session.topic ? `${session.topic}. ` : ''}Level ${session.level}. ${
          session.feedback_mode === 'instant' ? 'Corrections after each answer.' : 'Feedback at the end.'
        }`}
        actions={
          <>
            {open && (
              <button type="button" className="btn btn-outline-secondary" onClick={() => setConfirmEnd(true)}>
                End the conversation
              </button>
            )}
            {!open && (
              <button type="button" className="btn btn-outline-danger" onClick={() => setConfirmDelete(true)}>
                Delete this conversation
              </button>
            )}
          </>
        }
      />

      {notice && <Alert kind="warning">{notice}</Alert>}
      {recorder.error && (
        <Alert kind="danger">
          <strong>{recorder.error.title}.</strong> {recorder.error.help} You can type instead.
        </Alert>
      )}
      {voiceProblem && <Alert kind="info">{voiceProblem}</Alert>}

      <Card>
        <div className="tutor-log" role="log" aria-label="Conversation" aria-live="polite">
          <ol className="list-unstyled mb-0">
          {session.messages.map((m) => (
            <MessageItem key={m.seq} message={m} playing={playing === m.seq} canPlay={voiceOut} onPlay={() => void play(m.seq)} />
          ))}
          {sending && (
            <li>
              <Spinner label={sending === 'voice' ? 'Listening to what you said' : 'The tutor is thinking'} />
            </li>
          )}
            <li ref={endRef} aria-hidden="true" />
          </ol>
        </div>
      </Card>

      {open && (
        <div className="mt-3">
          <Card>
            {limitNote && <p className="small text-warning-emphasis">{limitNote}</p>}
            <form onSubmit={(e) => void submitText(e)} className="d-flex flex-column gap-2">
              <label htmlFor="tutor-draft" className="form-label fw-semibold mb-0">
                Your answer
              </label>
              <textarea
                id="tutor-draft"
                className="form-control"
                rows={3}
                maxLength={status.data?.max_text_chars ?? 1000}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                disabled={sending !== null || recording}
              />
              <div className="d-flex flex-wrap gap-2 align-items-center">
                <button type="submit" className="btn btn-primary" disabled={!draft.trim() || sending !== null || recording || session.turns_left <= 0}>
                  Send
                </button>
                {voiceIn && !recording && (
                  <button
                    type="button"
                    className="btn btn-outline-primary"
                    onClick={() => void startRecording()}
                    disabled={sending !== null || session.turns_left <= 0}
                  >
                    Speak your answer
                  </button>
                )}
                {recording && (
                  <>
                    <span className="recording-dot" aria-hidden="true" />
                    <span className="fw-semibold" role="status">
                      Recording
                    </span>
                    <button type="button" className="btn btn-success" onClick={() => void stopAndSend()}>
                      Stop and send
                    </button>
                  </>
                )}
                {voiceOut && (
                  <div className="form-check ms-auto">
                    <input
                      className="form-check-input"
                      type="checkbox"
                      id="read-aloud"
                      checked={readAloud}
                      onChange={(e) => setReadAloud(e.target.checked)}
                    />
                    <label className="form-check-label" htmlFor="read-aloud">
                      Read the tutor’s replies aloud
                    </label>
                  </div>
                )}
              </div>
              {recording && <MicMeter stream={recorder.stream} />}
              {!voiceIn && (
                <p className="small text-muted-sm mb-0">
                  {status.data && !status.data.voice_input
                    ? 'Speaking is not switched on yet, so type your answers.'
                    : 'Your browser cannot record here, so type your answers.'}
                </p>
              )}
            </form>
          </Card>
        </div>
      )}

      {!open && (
        <div className="mt-3">
          <Card>
            <p className="mb-2">This conversation has ended.</p>
            {session.report_status !== 'none' && (
              <Link to={`/app/tutor/${session.id}/feedback`} className="btn btn-primary me-2">
                See your feedback
              </Link>
            )}
            {session.report_status === 'none' && (
              <p className="text-muted-sm">It was too short for written feedback. Say a little more next time.</p>
            )}
            <Link to="/app/tutor" className="btn btn-outline-secondary">
              Back to the tutor
            </Link>
          </Card>
        </div>
      )}

      <ConfirmDialog
        open={confirmEnd}
        title="End the conversation?"
        confirmLabel="End it"
        busy={busy}
        onConfirm={() => void finish()}
        onCancel={() => setConfirmEnd(false)}
      >
        <p className="mb-0">
          After a few turns you get written feedback on what you said. You cannot add to the conversation afterwards.
        </p>
      </ConfirmDialog>
      <ConfirmDialog
        open={confirmDelete}
        title="Delete this conversation?"
        confirmLabel="Delete it"
        danger
        busy={busy}
        onConfirm={() => void remove()}
        onCancel={() => setConfirmDelete(false)}
      >
        <p className="mb-0">The messages and the feedback are deleted for good.</p>
      </ConfirmDialog>
    </>
  )
}

function MessageItem({
  message,
  playing,
  canPlay,
  onPlay,
}: {
  message: TutorMessage
  playing: boolean
  canPlay: boolean
  onPlay: () => void
}) {
  const mine = message.role === 'user'
  return (
    <li className={`tutor-message ${mine ? 'tutor-message-user' : 'tutor-message-tutor'}`}>
      <div className="small fw-semibold text-muted-sm">
        {mine ? 'You' : 'Tutor'}
        {mine && message.input_mode === 'voice' && <span className="fw-normal"> (spoken, as we heard it)</span>}
      </div>
      <p className="mb-1">{message.content}</p>
      {mine && message.corrections.length > 0 && (
        <ul className="tutor-corrections small mb-0">
          {message.corrections.map((c) => (
            <li key={c.said}>
              <q>{c.said}</q> → <strong>{c.better}</strong>. {c.explanation}
            </li>
          ))}
        </ul>
      )}
      {!mine && canPlay && (
        <button type="button" className="btn btn-sm btn-link p-0" onClick={onPlay} disabled={playing}>
          {playing ? 'Playing…' : 'Listen'}
          <span className="visually-hidden"> to this reply</span>
        </button>
      )}
    </li>
  )
}
