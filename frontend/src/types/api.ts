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
