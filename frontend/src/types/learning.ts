export type WordStatus = 'new' | 'learning' | 'learned'

export interface Word {
  id: string
  word: string
  definition: string | null
  example: string | null
  source: 'manual' | 'ai' | 'tutor' | 'mock_test'
  status: WordStatus
  interval_days: number
  repetitions: number
  lapses: number
  due_at: string
  last_reviewed_at: string | null
  created_at: string
}

export interface WordList {
  items: Word[]
  due: number
  counts: Record<WordStatus, number>
}

export interface DueList {
  items: Word[]
  total_due: number
}

export interface Suggestion {
  word: string
  definition: string
  example: string
  ai_generated: boolean
}

export interface QuizQuestion {
  item_id: string
  word: string
  options: { id: string; text: string }[]
}

export interface QuizAnswerResult {
  correct: boolean
  correct_definition: string | null
}

export interface MistakeExample {
  said: string
  better: string
  explanation: string
}

export interface Pattern {
  category: string
  label: string
  count: number
  repeated: boolean
  last_seen: string
  examples: MistakeExample[]
}

export interface PatternList {
  total: number
  patterns: Pattern[]
}

export interface ExerciseSet {
  id: string
  category: string
  label: string
  completed: boolean
  items: { sentence: string; options: string[] }[]
  ai_generated: boolean
}

export interface ExerciseScore {
  id: string
  score: number
  total: number
  results: {
    sentence: string
    options: string[]
    chosen: number
    correct_index: number
    correct: boolean
    explanation: string
  }[]
}

export interface Streak {
  current: number
  longest: number
  active_today: boolean
  days_this_week: number
}

export interface PracticeTask {
  kind: 'vocabulary_review' | 'grammar_practice' | 'tutor' | 'mock_test'
  title: string
  reason: string
  minutes: number
  path: string
  done: boolean
  suggested_mode: string | null
}

export interface Today {
  date: string
  timezone: string
  streak: Streak
  tasks: PracticeTask[]
  minutes_left: number
  minutes_are_estimates: boolean
}
