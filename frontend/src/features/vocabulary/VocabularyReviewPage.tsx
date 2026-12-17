import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { AsyncView, Card, EmptyState, PageHeader } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { fetchDue, reviewWord } from '../../services/learningApi'
import { normalizeApiError } from '../../utils/errors'
import { RATINGS } from '../../utils/learning'

/** Flashcards for the words that are due. The answer is hidden until the learner asks for it. */
export function VocabularyReviewPage() {
  const due = useAsync(fetchDue)
  const [position, setPosition] = useState(0)
  const [shown, setShown] = useState(false)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [reviewed, setReviewed] = useState(0)

  const items = due.data?.items ?? []
  const card = items[position]

  useEffect(() => {
    setShown(false)
  }, [position])

  async function rate(quality: number) {
    if (!card) return
    setBusy(true)
    setProblem(null)
    try {
      await reviewWord(card.id, quality)
      setReviewed((n) => n + 1)
      setPosition((p) => p + 1)
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader title="Review your words" actions={<Link to="/app/vocabulary" className="btn btn-outline-secondary">Back to your words</Link>} />
      {problem && <Alert kind="danger">{problem}</Alert>}
      <AsyncView loading={due.loading} error={due.error} onRetry={due.reload} label="Loading your words">
        {items.length === 0 && (
          <Card>
            <EmptyState title="Nothing to review right now">Words come back for review just before you would forget them.</EmptyState>
          </Card>
        )}
        {items.length > 0 && !card && (
          <Card title="Done for now">
            <p>
              You reviewed {reviewed} {reviewed === 1 ? 'word' : 'words'}.
              {due.data && due.data.total_due > items.length ? ' More are waiting.' : ''}
            </p>
            {due.data && due.data.total_due > items.length && (
              <button
                type="button"
                className="btn btn-primary me-2"
                onClick={() => {
                  setPosition(0)
                  due.reload()
                }}
              >
                Keep going
              </button>
            )}
            <Link to="/app/vocabulary" className="btn btn-outline-secondary">
              Back to your words
            </Link>
          </Card>
        )}
        {card && (
          <Card>
            <p className="small text-muted-sm" role="status">
              Word {position + 1} of {items.length}
            </p>
            <h2 className="display-6 mb-3">{card.word}</h2>
            {!shown ? (
              <button type="button" className="btn btn-primary" onClick={() => setShown(true)}>
                Show the meaning
              </button>
            ) : (
              <>
                <p className="lead mb-1">{card.definition ?? 'You have not saved a meaning for this word.'}</p>
                {card.example && <p className="text-muted-sm">“{card.example}”</p>}
                <fieldset className="mt-3">
                  <legend className="h6">How well did you remember it?</legend>
                  <div className="d-flex flex-wrap gap-2">
                    {RATINGS.map((r) => (
                      <button key={r.quality} type="button" className="btn btn-outline-primary" disabled={busy} onClick={() => void rate(r.quality)}>
                        {r.label}
                        <span className="d-block small text-muted-sm">{r.help}</span>
                      </button>
                    ))}
                  </div>
                </fieldset>
              </>
            )}
          </Card>
        )}
      </AsyncView>
    </>
  )
}
