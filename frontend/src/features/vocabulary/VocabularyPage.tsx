import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { AsyncView, Card, ConfirmDialog, EmptyState, PageHeader } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { addWord, deleteWord, listWords, suggestMeaning } from '../../services/learningApi'
import type { Word } from '../../types/learning'
import { normalizeApiError } from '../../utils/errors'
import { describeDue, STATUS_LABELS } from '../../utils/learning'

export function VocabularyPage() {
  const words = useAsync(listWords)
  const [word, setWord] = useState('')
  const [definition, setDefinition] = useState('')
  const [example, setExample] = useState('')
  const [fromAi, setFromAi] = useState(false)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [removing, setRemoving] = useState<Word | null>(null)

  async function suggest() {
    setBusy(true)
    setProblem(null)
    try {
      const s = await suggestMeaning(word.trim())
      setDefinition(s.definition)
      setExample(s.example)
      setFromAi(true)
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setProblem(null)
    try {
      await addWord({
        word: word.trim(),
        definition: definition.trim() || null,
        example: example.trim() || null,
        source: fromAi ? 'ai' : 'manual',
      })
      setWord('')
      setDefinition('')
      setExample('')
      setFromAi(false)
      words.reload()
    } catch (e) {
      setProblem(normalizeApiError(e).message)
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    if (!removing) return
    setBusy(true)
    try {
      await deleteWord(removing.id)
      setRemoving(null)
      words.reload()
    } catch (e) {
      setProblem(normalizeApiError(e).message)
      setRemoving(null)
    } finally {
      setBusy(false)
    }
  }

  const data = words.data
  return (
    <>
      <PageHeader
        title="Vocabulary Builder"
        subtitle="Save words you meet, then review them just before you would forget them."
        actions={
          <>
            <Link to="/app/vocabulary/review" className="btn btn-primary">
              Review{data && data.due > 0 ? ` (${data.due} due)` : ''}
            </Link>
            <Link to="/app/vocabulary/quiz" className="btn btn-outline-primary">
              Take a quiz
            </Link>
          </>
        }
      />
      {problem && <Alert kind="danger">{problem}</Alert>}

      <Card title="Add a word">
        <form onSubmit={(e) => void save(e)}>
          <div className="mb-2">
            <label htmlFor="vocab-word" className="form-label">
              Word or phrase
            </label>
            <div className="input-group">
              <input id="vocab-word" className="form-control" maxLength={80} value={word} onChange={(e) => setWord(e.target.value)} />
              <button type="button" className="btn btn-outline-secondary" onClick={() => void suggest()} disabled={busy || !word.trim()}>
                Suggest a meaning
              </button>
            </div>
          </div>
          <div className="mb-2">
            <label htmlFor="vocab-def" className="form-label">
              Meaning
            </label>
            <input
              id="vocab-def"
              className="form-control"
              maxLength={400}
              value={definition}
              onChange={(e) => {
                setDefinition(e.target.value)
                setFromAi(false)
              }}
            />
            {fromAi && <div className="form-text">Written by the AI. Check it before you rely on it, or change it.</div>}
          </div>
          <div className="mb-3">
            <label htmlFor="vocab-ex" className="form-label">
              Example sentence
            </label>
            <input id="vocab-ex" className="form-control" maxLength={300} value={example} onChange={(e) => setExample(e.target.value)} />
          </div>
          <button type="submit" className="btn btn-primary" disabled={busy || !word.trim()}>
            Save word
          </button>
        </form>
      </Card>

      <div className="mt-3">
        <Card title="Your words">
          <AsyncView loading={words.loading} error={words.error} onRetry={words.reload} label="Loading your words">
            {data && data.items.length === 0 && (
              <EmptyState title="No words yet">Words you save here are scheduled for review automatically.</EmptyState>
            )}
            {data && data.items.length > 0 && (
              <>
                <p className="small text-muted-sm">
                  {data.counts.new} new, {data.counts.learning} learning, {data.counts.learned} learned.
                </p>
                <div className="table-responsive">
                  <table className="table align-middle mb-0">
                    <caption className="visually-hidden">Your saved words</caption>
                    <thead>
                      <tr>
                        <th scope="col">Word</th>
                        <th scope="col">Meaning</th>
                        <th scope="col">Status</th>
                        <th scope="col">Next review</th>
                        <th scope="col">
                          <span className="visually-hidden">Actions</span>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.items.map((w) => (
                        <tr key={w.id}>
                          <th scope="row">{w.word}</th>
                          <td>
                            {w.definition ?? <span className="text-muted-sm">No meaning saved</span>}
                            {w.example && <div className="small text-muted-sm">“{w.example}”</div>}
                          </td>
                          <td>{STATUS_LABELS[w.status]}</td>
                          <td>{describeDue(w, new Date())}</td>
                          <td className="text-end">
                            <button
                              type="button"
                              className="btn btn-sm btn-link text-danger"
                              aria-label={`Delete ${w.word}`}
                              onClick={() => setRemoving(w)}
                            >
                              Delete
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </AsyncView>
        </Card>
      </div>

      <ConfirmDialog
        open={removing !== null}
        title="Delete this word?"
        confirmLabel="Delete word"
        danger
        busy={busy}
        onConfirm={() => void remove()}
        onCancel={() => setRemoving(null)}
      >
        <p className="mb-0">“{removing?.word}” and its review history are deleted.</p>
      </ConfirmDialog>
    </>
  )
}
