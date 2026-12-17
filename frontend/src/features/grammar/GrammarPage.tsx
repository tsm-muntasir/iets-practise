import { useState } from 'react'
import { Link } from 'react-router-dom'

import { Alert, Spinner } from '../../components/feedback'
import { AsyncView, Card, EmptyState, PageHeader } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { createExercises, fetchPatterns, submitExercises } from '../../services/learningApi'
import type { ExerciseScore, ExerciseSet } from '../../types/learning'
import { normalizeApiError } from '../../utils/errors'
import { describeScore } from '../../utils/learning'

export function GrammarPage() {
  const patterns = useAsync(fetchPatterns)
  const [working, setWorking] = useState<string | null>(null)
  const [set, setSet] = useState<ExerciseSet | null>(null)
  const [answers, setAnswers] = useState<number[]>([])
  const [score, setScore] = useState<ExerciseScore | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function start(category: string) {
    setWorking(category)
    setProblem(null)
    try {
      const made = await createExercises(category)
      setSet(made)
      setAnswers(made.items.map(() => -1))
      setScore(null)
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setWorking(null)
    }
  }

  async function handIn() {
    if (!set) return
    setBusy(true)
    setProblem(null)
    try {
      setScore(await submitExercises(set.id, answers))
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  function close() {
    setSet(null)
    setScore(null)
    patterns.reload()
  }

  if (set) {
    return (
      <>
        <PageHeader title={`Practise: ${set.label}`} subtitle="Questions written by the AI from mistakes you made." />
        {problem && <Alert kind="danger">{problem}</Alert>}
        {score ? (
          <Card title="Your result">
            <p className="h5" role="status">
              {describeScore(score.score, score.total)}
            </p>
            <ol className="mb-3">
              {score.results.map((r) => (
                <li key={r.sentence} className="mb-2">
                  <div>{r.sentence.replace('____', `[${r.options[r.correct_index]}]`)}</div>
                  <div className={r.correct ? 'text-success' : 'text-danger'}>
                    {r.correct ? 'Right.' : `Not quite. You chose “${r.options[r.chosen]}”.`}
                  </div>
                  <div className="small text-muted-sm">{r.explanation}</div>
                </li>
              ))}
            </ol>
            <button type="button" className="btn btn-primary" onClick={close}>
              Back to the grammar coach
            </button>
          </Card>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault()
              void handIn()
            }}
          >
            {set.items.map((item, i) => (
              <Card key={item.sentence} className="mb-3">
                <fieldset>
                  <legend className="h6">
                    {i + 1}. {item.sentence}
                  </legend>
                  {item.options.map((option, j) => (
                    <div className="form-check" key={option}>
                      <input
                        className="form-check-input"
                        type="radio"
                        name={`q${i}`}
                        id={`q${i}-${j}`}
                        checked={answers[i] === j}
                        onChange={() => setAnswers((a) => a.map((v, k) => (k === i ? j : v)))}
                      />
                      <label className="form-check-label" htmlFor={`q${i}-${j}`}>
                        {option}
                      </label>
                    </div>
                  ))}
                </fieldset>
              </Card>
            ))}
            <button type="submit" className="btn btn-primary" disabled={busy || answers.some((a) => a < 0)}>
              Hand in
            </button>
          </form>
        )}
      </>
    )
  }

  return (
    <>
      <PageHeader title="Grammar Coach" subtitle="The mistakes you actually made, grouped by kind, with practice for each." />
      {problem && <Alert kind="danger">{problem}</Alert>}
      <AsyncView loading={patterns.loading} error={patterns.error} onRetry={patterns.reload} label="Loading your mistakes">
        {patterns.data && patterns.data.patterns.length === 0 && (
          <Card>
            <EmptyState
              title="No mistakes recorded yet"
              action={
                <Link to="/app/tutor" className="btn btn-primary">
                  Talk with the tutor
                </Link>
              }
            >
              Mistakes appear here after a tutor conversation with corrections, or a mock test.
            </EmptyState>
          </Card>
        )}
        {patterns.data?.patterns.map((p) => (
          <div className="mb-3" key={p.category}>
            <Card title={p.label} headingLevel={2}>
              <p className="mb-2">
                {p.count} {p.count === 1 ? 'mistake' : 'mistakes'}
                {p.repeated && <span className="badge text-bg-warning ms-2">Keeps coming back</span>}
              </p>
              <ul className="list-unstyled small">
                {p.examples.map((e) => (
                  <li key={e.said} className="mb-1">
                    <q>{e.said}</q> → <strong>{e.better}</strong>. {e.explanation}
                  </li>
                ))}
              </ul>
              {working === p.category ? (
                <Spinner label="Writing your exercises" />
              ) : (
                <button type="button" className="btn btn-outline-primary" disabled={working !== null} onClick={() => void start(p.category)}>
                  Practise this<span className="visually-hidden">: {p.label}</span>
                </button>
              )}
            </Card>
          </div>
        ))}
      </AsyncView>
    </>
  )
}
