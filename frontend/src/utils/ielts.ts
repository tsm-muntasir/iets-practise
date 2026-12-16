import type { CriterionKey, MockTestSummary, MockTestView, ReportState, TestPhase } from '../types/ielts'

export const CRITERION_TITLES: Record<CriterionKey, string> = {
  fluency_coherence: 'Fluency and coherence',
  lexical_resource: 'Lexical resource',
  grammar_range_accuracy: 'Grammatical range and accuracy',
  pronunciation: 'Pronunciation',
}

export const CRITERION_ORDER: CriterionKey[] = [
  'fluency_coherence',
  'lexical_resource',
  'grammar_range_accuracy',
  'pronunciation',
]

/** 6 stays "6.0" so every band reads the same way. */
export function formatBand(band: number | null): string {
  return band === null ? 'Not scored' : band.toFixed(1)
}

/** "3_of_4" becomes "Estimated from 3 of 4 criteria". */
export function describeBasis(basis: string): string {
  const match = /^(\d)_of_(\d)$/.exec(basis)
  if (!match) return ''
  const [, used, total] = match
  return used === total ? 'Estimated from all 4 criteria' : `Estimated from ${used} of ${total} criteria`
}

export function isFinished(phase: TestPhase): boolean {
  return phase === 'processing' || phase === 'completed' || phase === 'failed' || phase === 'abandoned'
}

export function isActive(phase: TestPhase): boolean {
  return phase === 'part1' || phase === 'part2_prep' || phase === 'part2_speaking' || phase === 'part3'
}

export function phaseTitle(view: MockTestView): string {
  const { progress } = view
  switch (view.phase) {
    case 'part1':
      return `Part 1, question ${Math.min(progress.part1_done + 1, progress.part1_total)} of ${progress.part1_total}`
    case 'part2_prep':
      return 'Part 2, preparation'
    case 'part2_speaking':
      return 'Part 2, speaking'
    case 'part3':
      return `Part 3, question ${Math.min(progress.part3_done + 1, progress.part3_total)} of ${progress.part3_total}`
    default:
      return ''
  }
}

/** Share of the whole test already behind the learner, for a progress bar. */
export function overallProgress(view: MockTestView): number {
  const total = view.progress.part1_total + 1 + view.progress.part3_total
  let done = view.progress.part1_done
  if (view.phase === 'part2_prep' || view.phase === 'part2_speaking') done += view.phase === 'part2_prep' ? 0 : 0
  if (view.phase === 'part3') done += 1 + view.progress.part3_done
  if (isFinished(view.phase)) done = total
  return Math.round((done / total) * 100)
}

export function describeTestState(t: MockTestSummary): string {
  if (t.phase === 'abandoned') return 'Left before the end'
  if (t.phase === 'failed') return 'No report'
  if (t.phase === 'processing' || t.report_status === 'processing' || t.report_status === 'pending') {
    return isActive(t.phase) ? 'In progress' : 'Report being prepared'
  }
  if (t.phase === 'completed') return 'Report ready'
  return 'In progress'
}

export const MISSING_LABELS: Record<string, string> = {
  speech_recognition: 'speech recognition',
  ai_model: 'the AI model',
  recording_storage: 'recording storage',
}

export function describeMissing(missing: string[]): string {
  const names = missing.map((m) => MISSING_LABELS[m] ?? m)
  if (names.length === 0) return ''
  if (names.length === 1) return names[0] ?? ''
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
}

/** Whether to keep asking the server for the report. */
export function reportIsSettled(status: ReportState): boolean {
  return status === 'ready' || status === 'failed' || status === 'abandoned'
}

export function formatDuration(ms: number | null): string {
  if (ms === null) return ''
  const s = Math.round(ms / 1000)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}
