import type { Word, WordStatus } from '../types/learning'

/** The four buttons after a flashcard. Each maps to an SM-2 quality from 0 to 5. */
export const RATINGS: ReadonlyArray<{ quality: number; label: string; help: string }> = [
  { quality: 1, label: 'Again', help: 'I did not remember it' },
  { quality: 3, label: 'Hard', help: 'I remembered it with effort' },
  { quality: 4, label: 'Good', help: 'I remembered it' },
  { quality: 5, label: 'Easy', help: 'I knew it at once' },
]

export const STATUS_LABELS: Record<WordStatus, string> = {
  new: 'New',
  learning: 'Learning',
  learned: 'Learned',
}

/** "tomorrow", "in 6 days", "now". Dates are compared by the moment, not the calendar, because SM-2 works in whole days. */
export function describeDue(word: Pick<Word, 'due_at'>, now: Date): string {
  const due = Date.parse(word.due_at)
  if (Number.isNaN(due)) return ''
  const days = Math.ceil((due - now.getTime()) / 86_400_000)
  if (due <= now.getTime()) return 'Due now'
  if (days === 1) return 'Due tomorrow'
  return `Due in ${days} days`
}

export function describeStreak(current: number, activeToday: boolean): string {
  if (current === 0) return 'Practise today to start a streak.'
  const days = `${current} ${current === 1 ? 'day' : 'days'}`
  return activeToday ? `${days} in a row. Well done today.` : `${days} in a row. Practise today to keep it.`
}

export function describeScore(score: number, total: number): string {
  if (score === total) return `${score} out of ${total}. Every answer was right.`
  return `${score} out of ${total}.`
}
