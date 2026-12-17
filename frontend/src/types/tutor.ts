import type { Accent } from './api'

export type ModeId =
  | 'casual'
  | 'daily'
  | 'academic'
  | 'business'
  | 'job_interview'
  | 'ielts'
  | 'travel'
  | 'debate'
  | 'storytelling'

export type FeedbackMode = 'instant' | 'natural'
export type TutorLevel = 'A1' | 'A2' | 'B1' | 'B2' | 'C1' | 'C2'

export interface TutorMode {
  id: ModeId
  label: string
  description: string
}

export interface TutorStatus {
  available: boolean
  voice_input: boolean
  voice_output: boolean
  /** Names of what is not set up, never settings or secrets. */
  missing: string[]
  max_turns: number
  max_text_chars: number
}

export interface Correction {
  said: string
  better: string
  explanation: string
}

export interface TutorMessage {
  seq: number
  role: 'user' | 'assistant'
  content: string
  input_mode: 'voice' | 'text' | null
  corrections: Correction[]
  created_at: string
}

export type SessionStatus = 'active' | 'ended' | 'abandoned'
export type FeedbackStatus = 'none' | 'pending' | 'processing' | 'ready' | 'failed'

export interface TutorSession {
  id: string
  mode: ModeId
  topic: string | null
  level: TutorLevel
  feedback_mode: FeedbackMode
  accent: Accent
  status: SessionStatus
  user_turns: number
  turns_left: number
  report_status: FeedbackStatus
  started_at: string
  ended_at: string | null
  messages: TutorMessage[]
}

export interface StartTutorBody {
  mode: ModeId
  topic?: string | null
  feedback_mode?: FeedbackMode | null
  level?: TutorLevel | null
}

export interface TurnResult {
  user_message: TutorMessage
  reply: TutorMessage
  turns_left: number
  dropped_corrections: number
}

export interface NextStep {
  title: string
  how_to_practise: string
}

export interface TutorFeedback {
  disclaimer: string
  summary: string
  strengths: string[]
  recurring_errors: Correction[]
  vocabulary_suggestions: Correction[]
  useful_phrases: string[]
  next_steps: NextStep[]
  encouragement: string
  examples_dropped: number
}

export interface TutorReportResponse {
  session_id: string
  status: FeedbackStatus
  session_status: SessionStatus
  report: TutorFeedback | null
  error: { code: string | null; message: string } | null
  user_turns: number
}
