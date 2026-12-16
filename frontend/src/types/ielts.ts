import type { Accent, IeltsModule } from './api'

export type TestPhase =
  | 'created'
  | 'part1'
  | 'part2_prep'
  | 'part2_speaking'
  | 'part3'
  | 'processing'
  | 'completed'
  | 'failed'
  | 'abandoned'

export type ReportStatus = 'pending' | 'processing' | 'ready' | 'failed'

export interface ExamStatus {
  available: boolean
  /** Names of what is not set up: speech_recognition, ai_model, recording_storage. Never settings or secrets. */
  missing: string[]
  minimum_audio_ms: number
}

export interface Question {
  seq: number
  part: 1 | 2 | 3
  text: string
  seconds_allowed: number
}

export interface CueCard {
  topic: string
  prompt: string
  bullet_points: string[]
  closing_prompt: string
}

export interface Progress {
  part1_total: number
  part1_done: number
  part3_total: number
  part3_done: number
}

/** What the exam room needs. The server never sends questions that have not been asked yet. */
export interface MockTestView {
  id: string
  phase: TestPhase
  module: IeltsModule
  accent: Accent
  /** The server's clock when this was sent. The countdown is measured against it. */
  server_time: string
  phase_deadline_at: string | null
  seconds_left: number | null
  progress: Progress
  question: Question | null
  cue_card: CueCard | null
  notes: string | null
  can_start_speaking: boolean
  report_status: ReportStatus
  started_at: string
}

export interface MockTestSummary {
  id: string
  started_at: string
  phase: TestPhase
  report_status: ReportStatus
  overall_band: number | null
  overall_basis: string | null
  score_label: string | null
}

export type CriterionKey = 'fluency_coherence' | 'lexical_resource' | 'grammar_range_accuracy' | 'pronunciation'

export interface Evidence {
  quote: string
  comment: string
}

export interface AssessedCriterion {
  status: 'assessed'
  band: number
  summary: string
  confidence: 'low' | 'medium' | 'high'
  evidence: Evidence[]
}

export interface NotAssessedCriterion {
  status: 'not_assessed'
  band: null
  reason: string
}

export type Criterion = AssessedCriterion | NotAssessedCriterion

export interface LanguageIssue {
  said: string
  better: string
  explanation: string
}

export interface Priority {
  title: string
  why: string
  how_to_practise: string
}

export interface ReportWarning {
  code: string
  message: string
}

export interface EvaluationReportBody {
  score_label: string
  rubric_version: string
  scoring_method: string
  overall: { band: number | null; basis: string }
  criteria: Record<CriterionKey, Criterion>
  grammar_issues: LanguageIssue[]
  vocabulary_issues: LanguageIssue[]
  strengths: string[]
  weaknesses: string[]
  priorities: Priority[]
  model_answer: string
  practice_assignment: string
  warnings: ReportWarning[]
  quotes_dropped: number
}

export interface MeasuredSignals {
  word_count: number
  answered_questions: number
  total_questions: number
  fluency: {
    words_per_minute: number | null
    pause_count: number | null
    long_pause_count: number | null
    mean_pause_seconds: number | null
    filler_count: number
    fillers_per_100_words: number | null
    immediate_repetitions: number
    mean_confidence: number | null
  }
  lexical: { unique_words: number; mattr: number | null; mattr_reliable: boolean }
}

export interface Evaluation {
  id: string
  created_at: string
  provider: string
  model: string
  prompt_version: string
  rubric_version: string
  scoring_method: string
  is_estimate: boolean
  report: EvaluationReportBody
  signals: MeasuredSignals
}

export interface TurnSummary {
  seq: number
  part: 1 | 2 | 3
  question: string
  status: 'asked' | 'answered' | 'skipped'
  transcript: string | null
  has_audio: boolean
  duration_ms: number | null
}

export type ReportState = 'not_ready' | 'pending' | 'processing' | 'ready' | 'failed' | 'abandoned'

export interface ReportResponse {
  test_id: string
  phase: TestPhase
  status: ReportState
  started_at: string
  error: { code: string | null; message: string } | null
  evaluation: Evaluation | null
  turns: TurnSummary[]
}
