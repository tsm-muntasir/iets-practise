import { useEffect, useState } from 'react'

import { Alert, Spinner } from '../../components/feedback'
import { ConfirmDialog } from '../../components/ui'
import { deleteAudio, fetchAudio } from '../../services/ieltsApi'
import type { Criterion, CriterionKey, LanguageIssue, MeasuredSignals, TurnSummary } from '../../types/ielts'
import { normalizeApiError } from '../../utils/errors'
import { CRITERION_TITLES, describeBasis, formatBand, formatDuration } from '../../utils/ielts'

export function OverallBand({ band, basis, label }: { band: number | null; basis: string; label: string }) {
  return (
    <div className="overall-band">
      <div className="text-muted-sm small">Estimated overall band</div>
      <div className="overall-band-value" aria-label={`Estimated overall band ${formatBand(band)}`}>
        {formatBand(band)}
      </div>
      <div className="small">{describeBasis(basis)}</div>
      <p className="small fw-semibold mb-0 mt-1">{label}</p>
    </div>
  )
}

export function CriterionCard({ name, criterion }: { name: CriterionKey; criterion: Criterion }) {
  const title = CRITERION_TITLES[name]
  if (criterion.status === 'not_assessed') {
    return (
      <article className="criterion-card criterion-muted" aria-labelledby={`c-${name}`}>
        <h3 className="h6" id={`c-${name}`}>
          {title}: not assessed
        </h3>
        <p className="mb-0 small">{criterion.reason}</p>
      </article>
    )
  }
  return (
    <article className="criterion-card" aria-labelledby={`c-${name}`}>
      <div className="d-flex justify-content-between align-items-baseline gap-2">
        <h3 className="h6 mb-0" id={`c-${name}`}>
          {title}
        </h3>
        <span className="criterion-band" aria-label={`Estimated band ${formatBand(criterion.band)}`}>
          {formatBand(criterion.band)}
        </span>
      </div>
      <p className="mt-2 mb-2">{criterion.summary}</p>
      {criterion.confidence === 'low' && (
        <p className="small text-warning-emphasis mb-2">There was little evidence for this criterion, so treat it with care.</p>
      )}
      <p className="small fw-semibold mb-1">What you said</p>
      <ul className="list-unstyled mb-0">
        {criterion.evidence.map((e) => (
          <li key={e.quote} className="mb-2">
            <q>{e.quote}</q>
            <div className="small text-muted-sm">{e.comment}</div>
          </li>
        ))}
      </ul>
    </article>
  )
}

export function IssueTable({ caption, issues }: { caption: string; issues: LanguageIssue[] }) {
  if (issues.length === 0) return <p className="text-muted-sm mb-0">None found in what was said.</p>
  return (
    <div className="table-responsive">
      <table className="table align-top mb-0">
        <caption className="visually-hidden">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">You said</th>
            <th scope="col">Better</th>
            <th scope="col">Why</th>
          </tr>
        </thead>
        <tbody>
          {issues.map((i) => (
            <tr key={i.said}>
              <td>{i.said}</td>
              <td>{i.better}</td>
              <td>{i.explanation}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const number = (value: number | null, unit = ''): string => (value === null ? 'not measured' : `${value}${unit}`)

/** Numbers measured from the transcript and word timings. They are measurements, not scores. */
export function MeasuredSignalsList({ signals }: { signals: MeasuredSignals }) {
  const f = signals.fluency
  return (
    <dl className="row mb-0 small">
      <dt className="col-sm-6">Words you spoke</dt>
      <dd className="col-sm-6">{signals.word_count}</dd>
      <dt className="col-sm-6">Speaking rate</dt>
      <dd className="col-sm-6">{number(f.words_per_minute, ' words a minute')}</dd>
      <dt className="col-sm-6">Pauses of half a second or more</dt>
      <dd className="col-sm-6">
        {number(f.pause_count)}
        {f.long_pause_count !== null && f.long_pause_count > 0 ? ` (${f.long_pause_count} longer than 1.5 seconds)` : ''}
      </dd>
      <dt className="col-sm-6">Fillers such as “um”</dt>
      <dd className="col-sm-6">{f.filler_count} or more (speech recognition often leaves them out)</dd>
      <dt className="col-sm-6">Word variety (MATTR)</dt>
      <dd className="col-sm-6">
        {signals.lexical.mattr === null ? 'not measured' : signals.lexical.mattr}
        {signals.lexical.mattr !== null && !signals.lexical.mattr_reliable ? ' (short sample, less reliable)' : ''}
      </dd>
      <dt className="col-sm-6">How sure the speech recogniser was</dt>
      <dd className="col-sm-6">{f.mean_confidence === null ? 'not measured' : `${Math.round(f.mean_confidence * 100)}%`}</dd>
    </dl>
  )
}

/** Plays and deletes the learner's own recording of one answer. */
export function AnswerAudio({ testId, turn, onDeleted }: { testId: string; turn: TurnSummary; onDeleted: () => void }) {
  const [url, setUrl] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [confirming, setConfirming] = useState(false)

  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url)
    },
    [url],
  )

  async function load() {
    setBusy(true)
    setProblem(null)
    try {
      setUrl(URL.createObjectURL(await fetchAudio(testId, turn.seq)))
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    setBusy(true)
    try {
      await deleteAudio(testId, turn.seq)
      setUrl(null)
      setConfirming(false)
      onDeleted()
    } catch (e) {
      setProblem(normalizeApiError(e).message)
      setConfirming(false)
    } finally {
      setBusy(false)
    }
  }

  if (!turn.has_audio) return <p className="small text-muted-sm mb-0">The recording has been deleted. The transcript is kept.</p>
  return (
    <div>
      {url ? (
        // The transcript below is the text alternative for this recording.
        <audio controls src={url} aria-label={`Your recording of question ${turn.seq}`} className="w-100" />
      ) : (
        <button type="button" className="btn btn-sm btn-outline-primary" onClick={() => void load()} disabled={busy}>
          {busy ? 'Loading…' : `Play my recording (${formatDuration(turn.duration_ms)})`}
        </button>
      )}
      <button type="button" className="btn btn-sm btn-link text-danger" onClick={() => setConfirming(true)} disabled={busy}>
        Delete this recording
      </button>
      {problem && <Alert kind="danger">{problem}</Alert>}
      <ConfirmDialog
        open={confirming}
        title="Delete this recording?"
        confirmLabel="Delete recording"
        danger
        busy={busy}
        onConfirm={() => void remove()}
        onCancel={() => setConfirming(false)}
      >
        <p className="mb-0">The audio is deleted for good. The transcript and your report stay.</p>
      </ConfirmDialog>
    </div>
  )
}

export function Waiting({ message }: { message: string }) {
  return (
    <div className="text-center py-4">
      <Spinner label={message} />
      <p className="small text-muted-sm mt-2 mb-0">This page updates by itself. You can leave it and come back from your list of tests.</p>
    </div>
  )
}
