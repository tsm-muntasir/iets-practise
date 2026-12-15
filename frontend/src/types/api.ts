/** Types mirroring the backend's JSON. Kept in step with backend/app/schemas by hand until
 *  generated types are added (Phase 2 improvement). */

export type Level = 'A1' | 'A2' | 'B1' | 'B2' | 'C1' | 'C2'
export type IeltsStatus = 'not_planning' | 'preparing' | 'booked' | 'taken'
export type IeltsModule = 'academic' | 'general'
export type Accent = 'en-GB' | 'en-US'
export type DailyMinutes = 5 | 10 | 15 | 30 | 60
export type Goal =
  | 'conversation'
  | 'ielts_speaking'
  | 'pronunciation'
  | 'grammar'
  | 'vocabulary'
  | 'fluency'
  | 'job_interview'

export interface Profile {
  full_name: string
  native_language: string | null
  country: string | null
  timezone: string
  current_level: Level | null
  ielts_status: IeltsStatus | null
  ielts_module: IeltsModule | null
  target_band: string | null
  exam_date: string | null
  daily_minutes: number | null
  onboarding_completed_at: string | null
}

export interface Preferences {
  accent: Accent
  tts_voice: string | null
  feedback_mode: 'instant' | 'natural'
  recording_retention_days: number
  email_reminders: boolean
  reminder_time: string | null
}

export interface Me {
  id: string
  email: string
  email_verified: boolean
  has_password: boolean
  status: string
  roles: string[]
  profile: Profile
  preferences: Preferences
  goals: Goal[]
  onboarding_completed: boolean
  created_at: string
}

export interface AccessToken {
  access_token: string
  token_type: string
  expires_at: string
}

export interface MessageResponse {
  message: string
}

export interface RegisterBody {
  email: string
  password: string
  full_name: string
  accept_terms: boolean
  confirm_age: boolean
}

export interface ApiErrorBody {
  error: {
    code: string
    message: string
    details?: Record<string, unknown>
    request_id?: string | null
  }
}

export interface PlanPrice {
  provider: string
  kind: 'recurring' | 'prepaid_pass'
  interval: 'month' | 'year' | null
  duration_days: number | null
  currency: string
  amount_minor: number
}

export interface Entitlements {
  speaking_minutes_per_day: number
  mock_tests_per_month: number
  report_detail: 'basic' | 'detailed'
  grammar_vocab_analysis: 'basic' | 'full'
  pronunciation_lab: boolean
  analytics_level: 'basic' | 'standard' | 'advanced'
  study_plan: boolean
  priority_processing: boolean
  history_days: number | null
  vocabulary_notebook_limit: number
  ai_text_requests_per_day: number
  max_concurrent_sessions: number
  monthly_cost_ceiling_usd: number | null
}

export interface Plan {
  code: string
  name: string
  entitlements: Entitlements
  prices: PlanPrice[]
}

export interface PlansResponse {
  payments_enabled: boolean
  plans: Plan[]
}

export interface MyPlan {
  plan_code: string
  plan_name: string
  entitlements: Entitlements
  source: 'plan' | 'plan+override'
}

export interface LoginSession {
  id: string
  user_agent: string | null
  ip: string | null
  created_at: string
  last_used_at: string
  current: boolean
}

export interface DeletionScheduled {
  scheduled_for: string
  grace_days: number
}

export interface OnboardingBody {
  full_name?: string
  native_language: string
  current_level: Level
  ielts_status: IeltsStatus
  ielts_module: IeltsModule | null
  target_band: string | null
  exam_date: string | null
  daily_minutes: DailyMinutes
  goals: Goal[]
  timezone?: string
}

export interface ProfilePatch {
  full_name?: string
  native_language?: string
  country?: string
  timezone?: string
  current_level?: Level
  ielts_status?: IeltsStatus
  ielts_module?: IeltsModule | null
  target_band?: string | null
  exam_date?: string | null
  daily_minutes?: DailyMinutes
}

export interface PreferencesPatch {
  accent?: Accent
  feedback_mode?: 'instant' | 'natural'
  recording_retention_days?: number
  email_reminders?: boolean
}

export interface Allowance {
  feature: 'speaking_seconds' | 'mock_tests' | 'ai_text_requests'
  unit: 'seconds' | 'count'
  limit: number
  used: number
  remaining: number
  resets_at: string
  warning: 'near_limit' | 'exhausted' | null
}
