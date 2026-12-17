import { useState } from 'react'
import { Link } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { AsyncView, Card, PageHeader } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { answerQuiz, fetchQuiz } from '../../services/learningApi'
import type { QuizAnswerResult } from '../../types/learning'
import { normalizeApiError } from '../../utils/errors'

/** Match each word to its meaning, using the words the learner saved. */
export function VocabularyQuizPage() {
  const quiz = useAsync(fetchQuiz)
  const [position, setPosition] = useState(0)
  const [result, setResult] = useState<QuizAnswerResult | null>(null)
  const [chosen, setChosen] = useState<string | null>(null)
  const [score, setScore] = useState(0)
  const [problem, setProblem] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const questions = quiz.data ?? []
  const q = questions[position]

  async function choose(optionId: string) {
    if (!q || result) return
    setBusy(true)
    setProblem(null)
    try {
      const r = await answerQuiz(q.item_id, optionId)
      setChosen(optionId)
      setResult(r)
      if (r.correct) setScore((s) => s + 1)
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  function next() {
    setPosition((p) => p + 1)
    setResult(null)
    setChosen(null)
  }

  return (
    <>
      <PageHeader title="Vocabulary quiz" actions={<Link to="/app/vocabulary" className="btn btn-outline-secondary">Back to your words</Link>} />
      {problem && <Alert kind="danger">{problem}</Alert>}
      <AsyncView loading={quiz.loading} error={quiz.error} onRetry={quiz.reload} label="Preparing your quiz">
        {q && (
          <Card>
            <p className="small text-muted-sm" role="status">
              Question {position + 1} of {questions.length}
            </p>
            <fieldset>
              <legend className="h4">What does “{q.word}” mean?</legend>
              <div className="d-grid gap-2 mt-3">
                {q.options.map((o) => (
                  <button
                    key={o.id}
                    type="button"
                    className={`btn text-start ${chosen === o.id ? (result?.correct ? 'btn-success' : 'btn-danger') : 'btn-outline-secondary'}`}
                    disabled={busy || result !== null}
                    onClick={() => void choose(o.id)}
                  >
                    {o.text}
                  </button>
                ))}
              </div>
            </fieldset>
            {result && (
              <div className="mt-3" role="status">
                <p className="fw-semibold mb-1">{result.correct ? 'Right.' : 'Not quite.'}</p>
                {!result.correct && <p className="mb-2">“{q.word}” means: {result.correct_definition}</p>}
                <button type="button" className="btn btn-primary" onClick={next}>
                  {position + 1 < questions.length ? 'Next question' : 'See your score'}
                </button>
              </div>
            )}
          </Card>
        )}
        {questions.length > 0 && !q && (
          <Card title="Quiz finished">
            <p>
              You got {score} out of {questions.length}.
            </p>
            <Link to="/app/vocabulary" className="btn btn-primary">
              Back to your words
            </Link>
          </Card>
        )}
      </AsyncView>
    </>
  )
}
