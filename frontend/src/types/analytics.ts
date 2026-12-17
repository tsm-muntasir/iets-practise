export interface Streak {
  current: number
  longest: number
  active_today: boolean
  days_this_week: number
}

export interface Recommendation {
  kind: string
  title: string
  reason: string
  path: string
  /** True when the reason rests on an AI-estimated band. */
  estimated: boolean
}

export type CriteriaBands = Partial<Record<'fluency_coherence' | 'lexical_resource' | 'grammar_range_accuracy', number>>

export interface Overview {
  history_days: number | null
  timezone: string
  measured: {
    streak: Streak
    practice_days: number
    speaking_minutes: number
    sessions: number
    mock_tests: number
    tutor_conversations: number
    words_in_notebook: number
    words_learned: number
  }
  estimated: {
    score_label: string
    latest_overall: number | null
    latest_date: string | null
    criteria: CriteriaBands
    rubric_version: string | null
    scoring_method: string | null
    target_band: number | null
    progress_to_target: number | null
    mock_tests_scored: number
    series_count: number
  }
  recommendations: Recommendation[]
}

export interface MockSignal {
  id: string
  date: string
  words_per_minute: number | null
  fillers_per_100_words: number | null
  word_count: number | null
}

export interface ScoreSeries {
  rubric_version: string
  scoring_method: string
  points: { id: string; date: string; overall: number | null; criteria: CriteriaBands }[]
}

export interface Progress {
  history_days: number | null
  window_start: string | null
  weeks: string[]
  measured: {
    speaking_minutes: number[]
    practice_days: number[]
    mock_tests: number[]
    tutor_conversations: number[]
    words_added: number[]
    word_reviews: number[]
    mistakes: number[]
    words_in_notebook: number[]
    mock_signals: MockSignal[]
  }
  estimated: { score_label: string; target_band: number | null; series: ScoreSeries[] }
}

export interface Totals {
  practice_days: number
  speaking_minutes: number
  sessions: number
  mock_tests: number
  tutor_conversations: number
  words_added: number
  word_reviews: number
  mistakes: number
}

export interface Report {
  kind: 'weekly' | 'monthly'
  start: string
  end: string
  previous_start: string
  previous_end: string
  partial_by_plan: boolean
  history_days: number | null
  measured: {
    current: Totals
    previous: Totals
    change: Record<string, number>
    top_mistake: { category: string; label: string; count: number } | null
  }
  estimated: {
    score_label: string
    mock_tests: { id: string; date: string; overall: number | null; criteria: CriteriaBands; rubric_version: string; scoring_method: string }[]
    methods_in_period: number
  }
}

export interface HistoryItem {
  session_id: string
  kind: 'ielts_mock' | 'tutor'
  date: string
  started_at: string
  status: string
  duration_seconds: number | null
  speaking_seconds: number | null
  test_id: string | null
  report_status: string | null
  estimated_band: number | null
  band_basis: string | null
  tutor_session_id: string | null
  mode: string | null
  topic: string | null
}

export interface History {
  total: number
  offset: number
  items: HistoryItem[]
  history_days: number | null
  score_label: string
}

export interface Comparison {
  score_label: string
  older: { id: string; date: string; overall: number | null; criteria: CriteriaBands; measured: Record<string, number | null> }
  newer: { id: string; date: string; overall: number | null; criteria: CriteriaBands; measured: Record<string, number | null> }
  estimated: {
    comparable: boolean
    reason: string | null
    overall_change: number | null
    criteria_change: Record<string, number>
  }
  measured_change: Record<string, number | null>
}
