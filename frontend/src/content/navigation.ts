export interface ModuleInfo {
  id: string
  label: string
  path: string
  /** Phase in which the module is built. `null` means it is available now. */
  phase: number | null
  summary: string
  willInclude: string[]
}

/** The signed-in navigation, in the order from the product spec. */
export const APP_MODULES: ReadonlyArray<ModuleInfo> = [
  { id: 'overview', label: 'Overview', path: '/app', phase: null, summary: 'Your learning plan and next steps.', willInclude: [] },
  {
    id: 'ielts',
    label: 'IELTS Mock Test',
    path: '/app/ielts',
    phase: null,
    summary: 'A three-part IELTS Speaking practice test with a timed cue card and a written report.',
    willInclude: ['Part 1 interview, Part 2 cue card with one minute of preparation, Part 3 discussion', 'Recorded answers with a transcript', 'A report with estimated band scores, labelled as practice estimates'],
  },
  {
    id: 'tutor',
    label: 'AI Speaking Tutor',
    path: '/app/tutor',
    phase: null,
    summary: 'Speak with an AI tutor and get corrections that fit your level.',
    willInclude: ['Nine conversation modes, from casual chat to job interviews', 'Instant corrections or a full report at the end', 'Spoken replies in a British or American voice'],
  },
  {
    id: 'pronunciation',
    label: 'Pronunciation Lab',
    path: '/app/pronunciation',
    phase: 6,
    summary: 'Practise words and sentences and see which sounds need work.',
    willInclude: ['Word-level feedback, and phoneme-level feedback where the technology supports it', 'Playback of your recording and a reference voice', 'Clear labels for which accent each result uses'],
  },
  {
    id: 'grammar',
    label: 'Grammar Coach',
    path: '/app/grammar',
    phase: null,
    summary: 'See your mistakes with the corrected sentence and the rule behind it.',
    willInclude: ['Corrections from your own speaking', 'Patterns that repeat across sessions', 'Short exercises on those patterns'],
  },
  {
    id: 'vocabulary',
    label: 'Vocabulary Builder',
    path: '/app/vocabulary',
    phase: null,
    summary: 'Save words, then review them at the right time.',
    willInclude: ['A personal notebook with examples and audio', 'Flashcards and quizzes', 'Spaced repetition'],
  },
  {
    id: 'practice',
    label: 'Daily Practice',
    path: '/app/practice',
    phase: null,
    summary: 'A short daily set sized to the time you chose.',
    willInclude: ['Speaking, vocabulary, grammar, pronunciation and listening tasks', 'Streaks and weekly targets', 'Tasks chosen from your own weak areas'],
  },
  {
    id: 'analytics',
    label: 'Progress Analytics',
    path: '/app/analytics',
    phase: null,
    summary: 'Charts of how your speaking changes over time.',
    willInclude: ['Estimated band progression, kept separate from measured values like practice time', 'Weekly and monthly reports', 'Comparison between attempts'],
  },
  {
    id: 'history',
    label: 'Practice History',
    path: '/app/history',
    phase: null,
    summary: 'Every session and report in one place.',
    willInclude: ['Past mock tests and tutor sessions', 'Delete any recording whenever you like'],
  },
  { id: 'subscription', label: 'Subscription', path: '/app/subscription', phase: null, summary: 'Your plan and what it includes.', willInclude: [] },
  { id: 'settings', label: 'Settings', path: '/app/settings', phase: null, summary: 'Your profile, preferences, security and data.', willInclude: [] },
]

export function findModule(id: string): ModuleInfo | undefined {
  return APP_MODULES.find((m) => m.id === id)
}
