import { Link, useParams } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { Card, ErrorState, PageHeader } from '../../components/ui'
import type { ReportResponse } from '../../types/ielts'
import { CRITERION_ORDER } from '../../utils/ielts'
import { AnswerAudio, CriterionCard, IssueTable, MeasuredSignalsList, OverallBand, Waiting } from './ReportParts'
import { useReport } from './useReport'

export function ReportPage() {
  const { testId = '' } = useParams()
  const { report, error, timedOut, reload } = useReport(testId)

  if (!report) {
    return (
      <>
        <PageHeader title="Your report" />
        {error ? <ErrorState message={error} onRetry={() => void reload()} /> : <Waiting message="Loading your report" />}
      </>
    )
  }

  const back = (
    <Link to="/app/ielts" className="btn btn-outline-secondary">
      Back to the mock test
    </Link>
  )

  if (report.status === 'abandoned') {
    return (
      <>
        <PageHeader title="Your report" actions={back} />
        <Card>This test was left before the end, so there is no report.</Card>
      </>
    )
  }

  if (report.status === 'failed') {
    return (
      <>
        <PageHeader title="Your report" actions={back} />
        <Alert kind="danger">{report.error?.message ?? 'The report could not be produced.'}</Alert>
        <Transcripts report={report} testId={testId} reload={reload} />
      </>
    )
  }

  if (report.status !== 'ready' || !report.evaluation) {
    return (
      <>
        <PageHeader title="Your report" actions={back} />
        <Card>
          <Waiting message="Preparing your report" />
          {timedOut && (
            <Alert kind="warning">
              This is taking longer than expected. Your answers are saved. <button type="button" className="btn btn-link p-0" onClick={() => void reload()}>Check again</button>.
            </Alert>
          )}
        </Card>
      </>
    )
  }

  const { report: body, signals } = report.evaluation
  return (
    <>
      <PageHeader title="Your report" subtitle="An estimate of how this practice test might be scored." actions={back} />
      <Alert kind="info">{body.score_label}</Alert>

      <Card>
        <div className="d-flex flex-wrap gap-4 align-items-center">
          <OverallBand band={body.overall.band} basis={body.overall.basis} label={body.score_label} />
          <div className="flex-grow-1">
            {body.warnings.length > 0 && (
              <ul className="mb-0">
                {body.warnings.map((w) => (
                  <li key={w.code}>{w.message}</li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </Card>

      <h2 className="h5 mt-4">Estimated band for each criterion</h2>
      <div className="criteria-grid mt-2">
        {CRITERION_ORDER.map((name) => (
          <CriterionCard key={name} name={name} criterion={body.criteria[name]} />
        ))}
      </div>

      <div className="mt-3">
        <Card title="Your three priorities">
          <ol className="mb-0">
            {body.priorities.map((p) => (
              <li key={p.title} className="mb-2">
                <strong>{p.title}</strong>
                <div>{p.why}</div>
                <div className="small text-muted-sm">How to practise: {p.how_to_practise}</div>
              </li>
            ))}
          </ol>
        </Card>
      </div>

      <div className="row g-3 mt-0">
        <div className="col-md-6">
          <Card title="Strengths">
            <ul className="mb-0">
              {body.strengths.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
          </Card>
        </div>
        <div className="col-md-6">
          <Card title="To improve">
            <ul className="mb-0">
              {body.weaknesses.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
          </Card>
        </div>
      </div>

      <div className="mt-3">
        <Card title="Grammar to fix">
          <IssueTable caption="Grammar corrections from your answers" issues={body.grammar_issues} />
        </Card>
      </div>
      <div className="mt-3">
        <Card title="Vocabulary to improve">
          <IssueTable caption="Vocabulary suggestions from your answers" issues={body.vocabulary_issues} />
        </Card>
      </div>

      <div className="mt-3">
        <Card title="Practice before your next test">
          <p className="mb-0">{body.practice_assignment}</p>
        </Card>
      </div>

      <div className="mt-3">
        <Card title="An example answer">
          <p className="small text-muted-sm">
            Written by the AI for the Part 2 topic. Use it to see structure and vocabulary. Do not memorise it.
          </p>
          <p className="mb-0">{body.model_answer}</p>
        </Card>
      </div>

      <div className="mt-3">
        <Card title="What was measured">
          <p className="small text-muted-sm">
            These are counts taken from your transcript and the timing of your words. They are not scores.
          </p>
          <MeasuredSignalsList signals={signals} />
        </Card>
      </div>

      <div className="mt-3">
        <Transcripts report={report} testId={testId} reload={reload} />
      </div>

      <p className="small text-muted-sm mt-3">
        How this was made: {report.evaluation.scoring_method}, rubric {report.evaluation.rubric_version}, prompt{' '}
        {report.evaluation.prompt_version}. The bands have not yet been checked against ratings from qualified IELTS examiners.
      </p>
    </>
  )
}

function Transcripts({
  report,
  testId,
  reload,
}: {
  report: ReportResponse
  testId: string
  reload: () => Promise<void>
}) {
  if (report.turns.length === 0) return null
  return (
    <Card title="Questions, transcripts and recordings">
      <p className="small text-muted-sm">
        Transcripts come from speech recognition, which can make mistakes, especially with accents and background noise.
      </p>
      <ol className="list-unstyled mb-0">
        {report.turns.map((t) => (
          <li key={t.seq} className="turn-row">
            <p className="mb-1 fw-semibold">
              Part {t.part}: {t.question}
            </p>
            {t.status === 'skipped' && <p className="mb-1 text-muted-sm">No answer was recorded in time.</p>}
            {t.transcript !== null && t.transcript !== '' && <p className="mb-2">{t.transcript}</p>}
            {t.status === 'answered' && <AnswerAudio testId={testId} turn={t} onDeleted={() => void reload()} />}
          </li>
        ))}
      </ol>
    </Card>
  )
}
