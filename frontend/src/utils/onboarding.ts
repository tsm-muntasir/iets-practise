import type { DailyMinutes, Goal, IeltsModule, IeltsStatus, Level, Me, OnboardingBody } from '../types/api'
import type { FieldErrors } from './validation'

export const LEVELS: ReadonlyArray<{ value: Level; label: string; hint: string }> = [
  { value: 'A1', label: 'A1 Beginner', hint: 'I know basic words and phrases.' },
  { value: 'A2', label: 'A2 Elementary', hint: 'I can handle simple everyday conversations.' },
  { value: 'B1', label: 'B1 Intermediate', hint: 'I can talk about familiar topics, with some mistakes.' },
  { value: 'B2', label: 'B2 Upper intermediate', hint: 'I can speak fairly fluently on many topics.' },
  { value: 'C1', label: 'C1 Advanced', hint: 'I speak fluently and can handle complex topics.' },
  { value: 'C2', label: 'C2 Proficient', hint: 'I speak with near-native precision.' },
]

export const IELTS_STATUSES: ReadonlyArray<{ value: IeltsStatus; label: string }> = [
  { value: 'not_planning', label: 'I am not planning to take IELTS' },
  { value: 'preparing', label: 'I am preparing, with no date yet' },
  { value: 'booked', label: 'I have booked my test' },
  { value: 'taken', label: 'I have already taken it' },
]

export const IELTS_MODULES: ReadonlyArray<{ value: IeltsModule; label: string }> = [
  { value: 'academic', label: 'Academic' },
  { value: 'general', label: 'General Training' },
]

export const GOALS: ReadonlyArray<{ value: Goal; label: string }> = [
  { value: 'conversation', label: 'Improve conversational English' },
  { value: 'ielts_speaking', label: 'Prepare for IELTS Speaking' },
  { value: 'pronunciation', label: 'Improve pronunciation' },
  { value: 'grammar', label: 'Improve grammar' },
  { value: 'vocabulary', label: 'Expand vocabulary' },
  { value: 'fluency', label: 'Improve fluency' },
  { value: 'job_interview', label: 'Prepare for job interviews' },
]

export const DAILY_MINUTES: ReadonlyArray<DailyMinutes> = [5, 10, 15, 30, 60]

/** Half-band choices from 4.0 to 9.0. Lower targets are not offered because they are not common IELTS goals. */
export const TARGET_BANDS: ReadonlyArray<string> = Array.from({ length: 11 }, (_, i) => (4 + i * 0.5).toFixed(1))

export const NATIVE_LANGUAGES: ReadonlyArray<string> = [
  'Bengali',
  'Hindi',
  'Urdu',
  'Nepali',
  'Tamil',
  'Sinhala',
  'Punjabi',
  'Indonesian',
  'Vietnamese',
  'Thai',
  'Filipino',
  'Malay',
  'Arabic',
  'Chinese',
  'Other',
]

export interface OnboardingForm {
  nativeLanguage: string
  level: Level | ''
  ieltsStatus: IeltsStatus | ''
  ieltsModule: IeltsModule | ''
  targetBand: string
  examDate: string
  dailyMinutes: DailyMinutes | 0
  goals: Goal[]
}

export const EMPTY_ONBOARDING: OnboardingForm = {
  nativeLanguage: '',
  level: '',
  ieltsStatus: '',
  ieltsModule: '',
  targetBand: '',
  examDate: '',
  dailyMinutes: 0,
  goals: [],
}

export type OnboardingField = keyof OnboardingForm

/** Steps of the wizard, in order. Each lists the fields it collects. */
export const STEPS: ReadonlyArray<{ id: string; title: string; fields: ReadonlyArray<OnboardingField> }> = [
  { id: 'about', title: 'About you', fields: ['nativeLanguage', 'level'] },
  { id: 'ielts', title: 'IELTS', fields: ['ieltsStatus', 'ieltsModule', 'targetBand', 'examDate'] },
  { id: 'goals', title: 'Your goals', fields: ['goals'] },
  { id: 'time', title: 'Study time', fields: ['dailyMinutes'] },
]

export function isPlanningIelts(status: IeltsStatus | ''): boolean {
  return status === 'preparing' || status === 'booked'
}

/** `today` is injectable for tests. Compared as plain dates so time zones cannot shift the result. */
export function validateOnboardingStep(
  stepIndex: number,
  form: OnboardingForm,
  today: string = new Date().toISOString().slice(0, 10),
): FieldErrors<OnboardingField> {
  const errors: FieldErrors<OnboardingField> = {}
  const step = STEPS[stepIndex]
  if (!step) return errors
  const wants = (field: OnboardingField) => step.fields.includes(field)

  if (wants('nativeLanguage') && !form.nativeLanguage.trim()) errors.nativeLanguage = 'Choose your first language.'
  if (wants('level') && !form.level) errors.level = 'Choose the level that fits you best. You can change it later.'
  if (wants('ieltsStatus') && !form.ieltsStatus) errors.ieltsStatus = 'Tell us where you are with IELTS.'
  if (wants('ieltsModule') && isPlanningIelts(form.ieltsStatus) && !form.ieltsModule) {
    errors.ieltsModule = 'Choose Academic or General Training.'
  }
  if (wants('targetBand') && isPlanningIelts(form.ieltsStatus) && !form.targetBand) {
    errors.targetBand = 'Choose your target band score.'
  }
  if (wants('examDate') && form.examDate) {
    if (!isPlanningIelts(form.ieltsStatus)) errors.examDate = 'An exam date only applies if you are preparing for IELTS.'
    else if (!/^\d{4}-\d{2}-\d{2}$/.test(form.examDate) || Number.isNaN(Date.parse(form.examDate))) {
      errors.examDate = 'Enter a valid date.'
    } else if (form.examDate < today) errors.examDate = 'The exam date must be today or later.'
  }
  if (wants('goals') && form.goals.length === 0) errors.goals = 'Choose at least one goal.'
  if (wants('dailyMinutes') && !form.dailyMinutes) errors.dailyMinutes = 'Choose how long you can study each day.'
  return errors
}

/** Throws if the form is incomplete, so callers cannot send a half-filled body. */
export function toOnboardingBody(form: OnboardingForm, timezone?: string): OnboardingBody {
  if (!form.level || !form.ieltsStatus || !form.dailyMinutes) throw new Error('Onboarding form is incomplete')
  const planning = isPlanningIelts(form.ieltsStatus)
  const body: OnboardingBody = {
    native_language: form.nativeLanguage.trim(),
    current_level: form.level,
    ielts_status: form.ieltsStatus,
    ielts_module: planning && form.ieltsModule ? form.ieltsModule : null,
    target_band: planning && form.targetBand ? form.targetBand : null,
    exam_date: planning && form.examDate ? form.examDate : null,
    daily_minutes: form.dailyMinutes,
    goals: [...form.goals],
  }
  if (timezone) body.timezone = timezone
  return body
}

/** Pre-fill the wizard from what is already saved, so editing never loses data. */
export function formFromMe(me: Me): OnboardingForm {
  const p = me.profile
  return {
    nativeLanguage: p.native_language ?? '',
    level: p.current_level ?? '',
    ieltsStatus: p.ielts_status ?? '',
    ieltsModule: p.ielts_module ?? '',
    targetBand: p.target_band ? Number(p.target_band).toFixed(1) : '',
    examDate: p.exam_date ?? '',
    dailyMinutes: (p.daily_minutes as DailyMinutes | null) ?? 0,
    goals: [...me.goals],
  }
}

export function toggleGoal(goals: Goal[], goal: Goal): Goal[] {
  return goals.includes(goal) ? goals.filter((g) => g !== goal) : [...goals, goal]
}
