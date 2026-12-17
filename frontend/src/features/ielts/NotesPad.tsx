import { useEffect, useRef, useState } from 'react'

import { saveNotes } from '../../services/ieltsApi'

const MAX = 2000
const SAVE_AFTER_MS = 1000

/** Part 2 preparation notes. They are kept on the server so a reload does not lose them. */
export function NotesPad({ testId, initial, disabled }: { testId: string; initial: string | null; disabled?: boolean }) {
  const [text, setText] = useState(initial ?? '')
  const [state, setState] = useState<'saved' | 'saving' | 'failed'>('saved')
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const latest = useRef(text)
  latest.current = text

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current)
    },
    [],
  )

  function onChange(value: string) {
    setText(value)
    setState('saving')
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(() => {
      saveNotes(testId, latest.current).then(
        () => setState('saved'),
        () => setState('failed'),
      )
    }, SAVE_AFTER_MS)
  }

  return (
    <div>
      <label htmlFor="exam-notes" className="form-label fw-semibold">
        Your notes
      </label>
      <textarea
        id="exam-notes"
        className="form-control"
        rows={6}
        maxLength={MAX}
        value={text}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        aria-describedby="exam-notes-help"
      />
      <div id="exam-notes-help" className="d-flex justify-content-between small text-muted-sm mt-1">
        <span role="status">
          {state === 'saving' && 'Saving…'}
          {state === 'saved' && 'Saved'}
          {state === 'failed' && 'Could not save. Your notes are still on this page.'}
        </span>
        <span>
          {text.length} of {MAX}
        </span>
      </div>
    </div>
  )
}
