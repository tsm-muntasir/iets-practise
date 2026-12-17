import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { a11yViolations } from '../../test/a11y'
import type { ExerciseSet, PatternList, Today, Word, WordList } from '../../types/learning'
import { GrammarPage } from '../grammar/GrammarPage'
import { PracticePage } from '../practice/PracticePage'
import { VocabularyPage } from '../vocabulary/VocabularyPage'
import { VocabularyQuizPage } from '../vocabulary/VocabularyQuizPage'
import { VocabularyReviewPage } from '../vocabulary/VocabularyReviewPage'

const api = vi.hoisted(() => ({
  listWords: vi.fn(),
  addWord: vi.fn(),
  deleteWord: vi.fn(),
  fetchDue: vi.fn(),
  reviewWord: vi.fn(),
  suggestMeaning: vi.fn(),
  fetchQuiz: vi.fn(),
  answerQuiz: vi.fn(),
  fetchPatterns: vi.fn(),
  createExercises: vi.fn(),
  submitExercises: vi.fn(),
  fetchToday: vi.fn(),
}))
vi.mock('../../services/learningApi', () => api)

const word = (over: Partial<Word> = {}): Word => ({
  id: 'w1',
  word: 'ubiquitous',
  definition: 'Found everywhere.',
  example: 'Phones are ubiquitous.',
  source: 'manual',
  status: 'new',
  interval_days: 0,
  repetitions: 0,
  lapses: 0,
  due_at: '2020-01-01T00:00:00Z',
  last_reviewed_at: null,
  created_at: '2026-12-17T10:00:00Z',
  ...over,
})

const list = (items: Word[]): WordList => ({ items, due: items.length, counts: { new: items.length, learning: 0, learned: 0 } })

const PATTERNS: PatternList = {
  total: 4,
  patterns: [
    {
      category: 'article',
      label: 'Articles (a, an, the)',
      count: 3,
      repeated: true,
      last_seen: '2026-12-17T10:00:00Z',
      examples: [{ said: 'I saw dog', better: 'I saw a dog', explanation: 'Use a before a singular noun.' }],
    },
    { category: 'tense', label: 'Verb tenses', count: 1, repeated: false, last_seen: '2026-12-16T10:00:00Z', examples: [] },
  ],
}

const EXERCISES: ExerciseSet = {
  id: 'set1',
  category: 'article',
  label: 'Articles (a, an, the)',
  completed: false,
  ai_generated: true,
  items: [
    { sentence: 'She is ____ teacher.', options: ['a', 'an', 'the'] },
    { sentence: 'He ate ____ apple.', options: ['a', 'an', 'the'] },
  ],
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/app/vocabulary" element={<VocabularyPage />} />
        <Route path="/app/vocabulary/review" element={<VocabularyReviewPage />} />
        <Route path="/app/vocabulary/quiz" element={<VocabularyQuizPage />} />
        <Route path="/app/grammar" element={<GrammarPage />} />
        <Route path="/app/practice" element={<PracticePage />} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  api.listWords.mockResolvedValue(list([word()]))
  api.fetchDue.mockResolvedValue({ items: [word(), word({ id: 'w2', word: 'meticulous', definition: 'Very careful.', example: null })], total_due: 2 })
  api.fetchPatterns.mockResolvedValue(PATTERNS)
})

describe('VocabularyPage', () => {
  it('shows an empty notebook honestly', async () => {
    api.listWords.mockResolvedValue(list([]))
    renderAt('/app/vocabulary')
    expect(await screen.findByText('No words yet')).toBeInTheDocument()
  })

  it('lists words with their status and when they are next due', async () => {
    renderAt('/app/vocabulary')
    const row = (await screen.findByRole('rowheader', { name: 'ubiquitous' })).closest('tr')!
    expect(within(row).getByText('Found everywhere.')).toBeInTheDocument()
    expect(within(row).getByText('New')).toBeInTheDocument()
    expect(within(row).getByText('Due now')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Review \(1 due\)/ })).toHaveAttribute('href', '/app/vocabulary/review')
  })

  it('saves a word with the typed meaning and reloads the list', async () => {
    api.addWord.mockResolvedValue(word({ id: 'w9', word: 'resilient' }))
    const user = userEvent.setup()
    renderAt('/app/vocabulary')
    await user.type(await screen.findByLabelText('Word or phrase'), '  resilient ')
    await user.type(screen.getByLabelText('Meaning'), 'Able to recover.')
    await user.click(screen.getByRole('button', { name: 'Save word' }))
    await waitFor(() => expect(api.addWord).toHaveBeenCalledWith({ word: 'resilient', definition: 'Able to recover.', example: null, source: 'manual' }))
    await waitFor(() => expect(api.listWords).toHaveBeenCalledTimes(2))
  })

  it('fills in an AI-written meaning, says so, and saves it as AI-sourced until the learner edits it', async () => {
    api.suggestMeaning.mockResolvedValue({ word: 'resilient', definition: 'Able to recover quickly.', example: 'She is resilient.', ai_generated: true })
    api.addWord.mockResolvedValue(word())
    const user = userEvent.setup()
    renderAt('/app/vocabulary')
    await user.type(await screen.findByLabelText('Word or phrase'), 'resilient')
    await user.click(screen.getByRole('button', { name: 'Suggest a meaning' }))
    expect(await screen.findByText(/Written by the AI/)).toBeInTheDocument()
    expect(screen.getByLabelText('Meaning')).toHaveValue('Able to recover quickly.')
    await user.click(screen.getByRole('button', { name: 'Save word' }))
    await waitFor(() => expect(api.addWord).toHaveBeenCalledWith(expect.objectContaining({ source: 'ai' })))
  })

  it('shows the server message for a duplicate word', async () => {
    api.addWord.mockRejectedValue({ response: { status: 409, data: { error: { code: 'word_exists', message: 'That word is already in your notebook.', details: {} } } } })
    const user = userEvent.setup()
    renderAt('/app/vocabulary')
    await user.type(await screen.findByLabelText('Word or phrase'), 'ubiquitous')
    await user.click(screen.getByRole('button', { name: 'Save word' }))
    expect(await screen.findByText('That word is already in your notebook.')).toBeInTheDocument()
  })

  it('asks before deleting a word', async () => {
    api.deleteWord.mockResolvedValue(undefined)
    const user = userEvent.setup()
    renderAt('/app/vocabulary')
    await user.click(await screen.findByRole('button', { name: /Delete\s+ubiquitous/ }))
    expect(api.deleteWord).not.toHaveBeenCalled()
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete word' }))
    await waitFor(() => expect(api.deleteWord).toHaveBeenCalledWith('w1'))
  })

  it('has no accessibility violations', async () => {
    const { container } = renderAt('/app/vocabulary')
    await screen.findByRole('rowheader', { name: 'ubiquitous' })
    expect(await a11yViolations(container)).toEqual([])
  })
})

describe('VocabularyReviewPage', () => {
  it('hides the meaning until asked, then rates the word and moves on', async () => {
    api.reviewWord.mockResolvedValue(word())
    const user = userEvent.setup()
    renderAt('/app/vocabulary/review')
    expect(await screen.findByRole('heading', { name: 'ubiquitous' })).toBeInTheDocument()
    expect(screen.queryByText('Found everywhere.')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Show the meaning' }))
    expect(screen.getByText('Found everywhere.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /^Good/ }))
    await waitFor(() => expect(api.reviewWord).toHaveBeenCalledWith('w1', 4))
    expect(await screen.findByRole('heading', { name: 'meticulous' })).toBeInTheDocument()
    expect(screen.queryByText('Very careful.')).not.toBeInTheDocument() // the next card starts hidden
  })

  it('sends the quality for each button', async () => {
    api.reviewWord.mockResolvedValue(word())
    const user = userEvent.setup()
    renderAt('/app/vocabulary/review')
    await user.click(await screen.findByRole('button', { name: 'Show the meaning' }))
    await user.click(screen.getByRole('button', { name: /^Again/ }))
    await waitFor(() => expect(api.reviewWord).toHaveBeenCalledWith('w1', 1))
    await user.click(await screen.findByRole('button', { name: 'Show the meaning' }))
    await user.click(screen.getByRole('button', { name: /^Easy/ }))
    await waitFor(() => expect(api.reviewWord).toHaveBeenLastCalledWith('w2', 5))
    expect(await screen.findByText(/You reviewed 2 words/)).toBeInTheDocument()
  })

  it('says when nothing is due', async () => {
    api.fetchDue.mockResolvedValue({ items: [], total_due: 0 })
    renderAt('/app/vocabulary/review')
    expect(await screen.findByText('Nothing to review right now')).toBeInTheDocument()
  })

  it('has no accessibility violations', async () => {
    const user = userEvent.setup()
    const { container } = renderAt('/app/vocabulary/review')
    await user.click(await screen.findByRole('button', { name: 'Show the meaning' }))
    expect(await a11yViolations(container)).toEqual([])
  })
})

describe('VocabularyQuizPage', () => {
  const questions = [
    { item_id: 'a', word: 'alpha', options: [{ id: 'a', text: 'first' }, { id: 'b', text: 'second' }, { id: 'c', text: 'third' }, { id: 'd', text: 'fourth' }] },
  ]

  it('marks an answer, explains a wrong one, and shows the score', async () => {
    api.fetchQuiz.mockResolvedValue(questions)
    api.answerQuiz.mockResolvedValue({ correct: false, correct_definition: 'first' })
    const user = userEvent.setup()
    renderAt('/app/vocabulary/quiz')
    await user.click(await screen.findByRole('button', { name: 'second' }))
    expect(api.answerQuiz).toHaveBeenCalledWith('a', 'b')
    expect(await screen.findByText('Not quite.')).toBeInTheDocument()
    expect(screen.getByText(/“alpha” means: first/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'See your score' }))
    expect(await screen.findByText('You got 0 out of 1.')).toBeInTheDocument()
  })

  it('shows the server’s explanation when there are too few words', async () => {
    api.fetchQuiz.mockRejectedValue({ response: { status: 409, data: { error: { code: 'not_enough_words', message: 'Add at least 4 words with meanings to take a quiz.', details: {} } } } })
    renderAt('/app/vocabulary/quiz')
    expect(await screen.findByText(/Add at least 4 words/)).toBeInTheDocument()
  })

  it('has no accessibility violations', async () => {
    api.fetchQuiz.mockResolvedValue(questions)
    const { container } = renderAt('/app/vocabulary/quiz')
    await screen.findByRole('button', { name: 'second' })
    expect(await a11yViolations(container)).toEqual([])
  })
})

describe('GrammarPage', () => {
  it('points an empty coach at the tutor', async () => {
    api.fetchPatterns.mockResolvedValue({ total: 0, patterns: [] })
    renderAt('/app/grammar')
    expect(await screen.findByText('No mistakes recorded yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Talk with the tutor' })).toHaveAttribute('href', '/app/tutor')
  })

  it('shows the learner’s own mistakes grouped by kind, and flags the ones that repeat', async () => {
    renderAt('/app/grammar')
    const card = (await screen.findByRole('heading', { name: 'Articles (a, an, the)' })).closest('section')!
    expect(within(card).getByText('3 mistakes')).toBeInTheDocument()
    expect(within(card).getByText('Keeps coming back')).toBeInTheDocument()
    expect(within(card).getByText('I saw dog')).toBeInTheDocument()
    const other = screen.getByRole('heading', { name: 'Verb tenses' }).closest('section')!
    expect(within(other).getByText('1 mistake')).toBeInTheDocument()
    expect(within(other).queryByText('Keeps coming back')).not.toBeInTheDocument()
  })

  it('runs an exercise: all questions must be answered before handing in, then shows the result', async () => {
    api.createExercises.mockResolvedValue(EXERCISES)
    api.submitExercises.mockResolvedValue({
      id: 'set1',
      score: 1,
      total: 2,
      results: [
        { sentence: 'She is ____ teacher.', options: ['a', 'an', 'the'], chosen: 0, correct_index: 0, correct: true, explanation: 'Use a before a consonant sound.' },
        { sentence: 'He ate ____ apple.', options: ['a', 'an', 'the'], chosen: 0, correct_index: 1, correct: false, explanation: 'Use an before a vowel sound.' },
      ],
    })
    const user = userEvent.setup()
    renderAt('/app/grammar')
    await user.click((await screen.findAllByRole('button', { name: /Practise this/ }))[0]!)
    expect(api.createExercises).toHaveBeenCalledWith('article')
    expect(await screen.findByText(/Questions written by the AI/)).toBeInTheDocument()
    const hand = screen.getByRole('button', { name: 'Hand in' })
    expect(hand).toBeDisabled()
    const radios = screen.getAllByRole('radio', { name: 'a' })
    await user.click(radios[0]!)
    expect(hand).toBeDisabled()
    await user.click(radios[1]!)
    await user.click(hand)
    expect(api.submitExercises).toHaveBeenCalledWith('set1', [0, 0])
    expect(await screen.findByText('1 out of 2.')).toBeInTheDocument()
    expect(screen.getByText(/You chose “a”/)).toBeInTheDocument()
    expect(screen.getByText('Use an before a vowel sound.')).toBeInTheDocument()
  })

  it('shows the server message when exercises cannot be made', async () => {
    api.createExercises.mockRejectedValue({ response: { status: 503, data: { error: { code: 'exercises_unavailable', message: 'Exercises are not available yet.', details: {} } } } })
    const user = userEvent.setup()
    renderAt('/app/grammar')
    await user.click((await screen.findAllByRole('button', { name: /Practise this/ }))[0]!)
    expect(await screen.findByText('Exercises are not available yet.')).toBeInTheDocument()
  })

  it('has no accessibility violations', async () => {
    const { container } = renderAt('/app/grammar')
    await screen.findByRole('heading', { name: 'Verb tenses' })
    expect(await a11yViolations(container)).toEqual([])
  })
})

describe('PracticePage', () => {
  const TODAY: Today = {
    date: '2026-12-17',
    timezone: 'Asia/Dhaka',
    streak: { current: 3, longest: 5, active_today: false, days_this_week: 2 },
    minutes_left: 17,
    minutes_are_estimates: true,
    tasks: [
      { kind: 'vocabulary_review', title: 'Review your words', reason: '12 words are due for review.', minutes: 5, path: '/app/vocabulary', done: false, suggested_mode: null },
      { kind: 'tutor', title: 'Talk with the tutor', reason: 'Speaking is the fastest way to improve it.', minutes: 10, path: '/app/tutor', done: true, suggested_mode: 'casual' },
    ],
  }

  it('shows the streak, every task with its reason, and what is already done', async () => {
    api.fetchToday.mockResolvedValue(TODAY)
    renderAt('/app/practice')
    expect(await screen.findByText('3 days in a row. Practise today to keep it.')).toBeInTheDocument()
    expect(screen.getByText(/Days follow your own time zone \(Asia\/Dhaka\)/)).toBeInTheDocument()
    expect(screen.getByText(/12 words are due for review/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Start: Review your words/ })).toHaveAttribute('href', '/app/vocabulary')
    expect(screen.getByText('Done today')).toBeInTheDocument()
    expect(screen.getByText(/Times are estimates/)).toBeInTheDocument()
  })

  it('does not invent a streak for a new learner', async () => {
    api.fetchToday.mockResolvedValue({ ...TODAY, streak: { current: 0, longest: 0, active_today: false, days_this_week: 0 } })
    renderAt('/app/practice')
    expect(await screen.findByText('Practise today to start a streak.')).toBeInTheDocument()
  })

  it('has no accessibility violations', async () => {
    api.fetchToday.mockResolvedValue(TODAY)
    const { container } = renderAt('/app/practice')
    await screen.findByRole('heading', { name: 'Today’s plan' })
    expect(await a11yViolations(container)).toEqual([])
  })
})
