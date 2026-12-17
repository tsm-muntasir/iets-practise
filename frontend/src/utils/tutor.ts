import type { FeedbackMode, TutorLevel, TutorMode, TutorSession } from '../types/tutor'
export const LEVEL_OPTIONS: ReadonlyArray<{ value: TutorLevel | ''; label: string }> = [
  { value: '', label: 'Use the level in my profile' },
  { value: 'A1', label: 'A1 Beginner' },
  { value: 'A2', label: 'A2 Elementary' },
  { value: 'B1', label: 'B1 Intermediate' },
  { value: 'B2', label: 'B2 Upper intermediate' },
  { value: 'C1', label: 'C1 Advanced' },
  { value: 'C2', label: 'C2 Proficient' },
]

export const FEEDBACK_OPTIONS: ReadonlyArray<{ value: FeedbackMode; label: string; help: string }> = [
  { value: 'natural', label: 'Natural conversation', help: 'No interruptions. Written feedback comes at the end.' },
  { value: 'instant', label: 'Instant corrections', help: 'The tutor points out important mistakes after each answer.' },
]

export function modeLabel(modes: ReadonlyArray<TutorMode>, id: string): string {
  return modes.find((m) => m.id === id)?.label ?? id
}

export const MISSING_LABELS: Record<string, string> = { ai_model: 'the AI model' }

export function describeMissing(missing: string[]): string {
  return missing.map((m) => MISSING_LABELS[m] ?? m).join(' and ')
}

export function isOpen(session: Pick<TutorSession, 'status'>): boolean {
  return session.status === 'active'
}

/** "3 turns left" or a plain sentence once the limit is close. */
export function describeTurnsLeft(turnsLeft: number): string {
  if (turnsLeft <= 0) return 'This conversation has reached its limit. End it and start another.'
  if (turnsLeft <= 5) return `${turnsLeft} ${turnsLeft === 1 ? 'turn' : 'turns'} left in this conversation.`
  return ''
}

export function describeSessionState(session: Pick<TutorSession, 'status' | 'report_status'>): string {
  if (session.status === 'active') return 'In progress'
  if (session.status === 'abandoned') return 'Left early'
  switch (session.report_status) {
    case 'ready':
      return 'Feedback ready'
    case 'pending':
    case 'processing':
      return 'Feedback being prepared'
    case 'failed':
      return 'No feedback'
    default:
      return 'Ended'
  }
}

/** Longest a spoken answer can be, matching the server. The recorder stops by itself at this point. */
export const MAX_SPOKEN_SECONDS = 120
