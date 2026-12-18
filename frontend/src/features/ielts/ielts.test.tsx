import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { LocationProbe, makeUser } from '../../test/helpers'
import { a11yViolations } from '../../test/a11y'
import type { MockTestView, ReportResponse } from '../../types/ielts'
import { ExamRoomPage } from './ExamRoomPage'
import { IeltsHomePage } from './IeltsHomePage'
import { ReportPage } from './ReportPage'

const api = vi.hoisted(() => ({
  fetchExamStatus: vi.fn(),
  listTests: vi.fn(),
  startTest: vi.fn(),
  getTest: vi.fn(),
  saveNotes: vi.fn(),
  beginSpeaking: vi.fn(),
  leaveTest: vi.fn(),
  uploadAnswer: vi.fn(),
  getReport: vi.fn(),
  fetchAudio: vi.fn(),
  deleteAudio: vi.fn(),
}))
const users = vi.hoisted(() => ({ fetchAllowances: vi.fn() }))
const recorder = vi.hoisted(() => ({
  prepare: vi.fn(),
  start: vi.fn(),
  stop: vi.fn(),
  release: vi.fn(),
}))

vi.mock('../../services/ieltsApi', () => api)
vi.mock('../../services/usersApi', () => users)
vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ user: makeUser({ email_verified: true }) }) }))
vi.mock('../../hooks/useRecorder', () => ({
  browserCapability: () => ({ ok: true, error: null }),
  useMicLevel: () => 0,
  useRecorder: () => ({ status: 'ready', error: null, stream: null, ...recorder }),
}))

const FAR = '2099-01-01T00:00:00.000Z'

function view(over: Partial<MockTestView> = {}): MockTestView {
  return {
    id: 'test-1',
    phase: 'part1',
    module: 'academic',
    accent: 'en-GB',
    server_time: new Date().toISOString(),
    phase_deadline_at: FAR,
    seconds_left: 60,
    progress: { part1_total: 8, part1_done: 0, part3_total: 5, part3_done: 0 },
    question: { seq: 1, part: 1, text: 'Where is your hometown?', seconds_allowed: 60 },
    cue_card: null,
    notes: null,
    can_start_speaking: false,
    report_status: 'pending',
    started_at: '2026-12-15T10:00:00Z',
    ...over,
  }
}

function criterion(band: number) {
  return {
    status: 'assessed' as const,
    band,
    summary: 'Keeps going with some hesitation.',
    confidence: 'medium' as const,
    evidence: [
      { quote: 'I usually go to the market', comment: 'A clear idea.' },
      { quote: 'the people are friendly', comment: 'Links two ideas.' },
    ],
  }
}

const READY: ReportResponse = {
  test_id: 'test-1',
  phase: 'completed',
  status: 'ready',
  started_at: '2026-12-15T10:00:00Z',
  error: null,
  turns: [
    { seq: 1, part: 1, question: 'Where is your hometown?', status: 'answered', transcript: 'I live in a small town.', has_audio: true, duration_ms: 14000 },
    { seq: 2, part: 1, question: 'Do you work?', status: 'skipped', transcript: null, has_audio: false, duration_ms: null },
  ],
  evaluation: {
    id: 'e1',
    created_at: '2026-12-15T10:20:00Z',
    provider: 'p',
    model: 'm',
    prompt_version: 'ielts.speaking_evaluation@v1',
    rubric_version: 'speakmaster-speaking-rubric-v1',
    scoring_method: 'llm_rubric_v1+signals_v1',
    is_estimate: true,
    signals: {
      word_count: 410,
      answered_questions: 13,
      total_questions: 14,
      fluency: { words_per_minute: 118.2, pause_count: 9, long_pause_count: 1, mean_pause_seconds: 0.9, filler_count: 3, fillers_per_100_words: 0.7, immediate_repetitions: 2, mean_confidence: 0.94 },
      lexical: { unique_words: 150, mattr: 0.71, mattr_reliable: true },
    },
    report: {
      score_label: 'AI-generated practice estimate — not an official IELTS score.',
      rubric_version: 'speakmaster-speaking-rubric-v1',
      scoring_method: 'llm_rubric_v1+signals_v1',
      overall: { band: 6, basis: '3_of_4' },
      criteria: {
        fluency_coherence: criterion(6.5),
        lexical_resource: criterion(6),
        grammar_range_accuracy: criterion(6),
        pronunciation: { status: 'not_assessed', band: null, reason: 'Pronunciation needs acoustic analysis, which is not switched on yet.' },
      },
      grammar_issues: [{ said: 'because it is cheaper', better: 'because it is cheaper than the supermarket', explanation: 'Say what you compare with.' }],
      vocabulary_issues: [],
      strengths: ['Friendly, clear answers.'],
      weaknesses: ['Answers stay short.'],
      priorities: [
        { title: 'Extend answers', why: 'Longer answers show range.', how_to_practise: 'Add a reason and an example.' },
        { title: 'Use linking words', why: 'It helps flow.', how_to_practise: 'Practise because, although.' },
        { title: 'Vary vocabulary', why: 'Repeated words limit the score.', how_to_practise: 'Keep a notebook.' },
      ],
      model_answer: 'I would like to describe a market I visit every week.',
      practice_assignment: 'Record a two minute answer about a place you like.',
      warnings: [
        { code: 'pronunciation_not_assessed', message: 'Pronunciation is not assessed yet.' },
        { code: 'not_calibrated', message: 'These bands have not yet been checked against examiner ratings.' },
      ],
      quotes_dropped: 0,
    },
  },
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/app/ielts" element={<IeltsHomePage />} />
        <Route path="/app/ielts/:testId" element={<ExamRoomPage />} />
        <Route path="/app/ielts/:testId/report" element={<ReportPage />} />
      </Routes>
      <LocationProbe />
    </MemoryRouter>,
  )
}

const allowance = (remaining: number) => [
  { feature: 'mock_tests', unit: 'count', limit: 1, used: 1 - remaining, remaining, resets_at: FAR, warning: null },
]

beforeEach(() => {
  vi.clearAllMocks()
  api.fetchExamStatus.mockResolvedValue({ available: true, missing: [], minimum_audio_ms: 500 })
  api.listTests.mockResolvedValue([])
  users.fetchAllowances.mockResolvedValue(allowance(1))
  api.getTest.mockResolvedValue(view())
  api.getReport.mockResolvedValue(READY)
  recorder.prepare.mockResolvedValue(true)
  recorder.start.mockResolvedValue(true)
  recorder.stop.mockResolvedValue({ blob: new Blob(['audio'], { type: 'audio/webm' }), durationMs: 5000 })
})

describe('IeltsHomePage', () => {
  it('says what is missing and keeps the start button off when the test cannot run', async () => {
    api.fetchExamStatus.mockResolvedValue({ available: false, missing: ['speech_recognition', 'ai_model'], minimum_audio_ms: 500 })
    renderAt('/app/ielts')
    expect(await screen.findByText(/needs speech recognition and the AI model/)).toBeInTheDocument()
    expect(screen.getByText(/Nothing will be charged/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Start the mock test' })).toBeDisabled()
  })

  it('shows the score label and what is not scored yet', async () => {
    renderAt('/app/ielts')
    expect((await screen.findAllByText(/not an official IELTS score/)).length).toBeGreaterThan(0)
    expect(screen.getByText(/Pronunciation is not scored yet/)).toBeInTheDocument()
  })

  it('asks for confirmation, then starts and opens the exam room', async () => {
    api.startTest.mockResolvedValue(view({ id: 'new-test' }))
    const user = userEvent.setup()
    renderAt('/app/ielts')
    const start = await screen.findByRole('button', { name: 'Start the mock test' })
    await waitFor(() => expect(start).toBeEnabled())
    await user.click(start)
    expect(api.startTest).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: 'Start now' }))
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/app/ielts/new-test'))
    expect(api.startTest).toHaveBeenCalledWith('academic', null)
  })

  it('shows the server message when the allowance is used up', async () => {
    users.fetchAllowances.mockResolvedValue(allowance(1))
    api.startTest.mockRejectedValue({ response: { status: 402, data: { error: { code: 'quota_exceeded', message: 'You have used your allowance for now.', details: {} } } } })
    const user = userEvent.setup()
    renderAt('/app/ielts')
    const start = await screen.findByRole('button', { name: 'Start the mock test' })
    await waitFor(() => expect(start).toBeEnabled())
    await user.click(start)
    await user.click(screen.getByRole('button', { name: 'Start now' }))
    expect(await screen.findByText('You have used your allowance for now.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'See your plan and upgrade options' })).toHaveAttribute('href', '/app/subscription')
  })

  it('is disabled when there are no mock tests left', async () => {
    users.fetchAllowances.mockResolvedValue(allowance(0))
    renderAt('/app/ielts')
    expect(await screen.findByText(/no mock tests left/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Start the mock test' })).toBeDisabled()
  })

  it('sends a learner with a running test back to it instead of offering a new one', async () => {
    api.listTests.mockResolvedValue([
      { id: 'running', started_at: '2026-12-15T10:00:00Z', phase: 'part1', report_status: 'pending', overall_band: null, overall_basis: null, score_label: null },
    ])
    renderAt('/app/ielts')
    const link = await screen.findByRole('link', { name: 'Go back to your test' })
    expect(link).toHaveAttribute('href', '/app/ielts/running')
    expect(screen.queryByRole('button', { name: 'Start the mock test' })).not.toBeInTheDocument()
  })

  it('lists past tests with the label next to every score', async () => {
    api.listTests.mockResolvedValue([
      { id: 'done', started_at: '2026-12-15T10:00:00Z', phase: 'completed', report_status: 'ready', overall_band: 6.5, overall_basis: '3_of_4', score_label: 'AI-generated practice estimate — not an official IELTS score.' },
    ])
    renderAt('/app/ielts')
    const row = (await screen.findByText('6.5')).closest('tr')!
    expect(within(row).getByText(/not an official IELTS score/)).toBeInTheDocument()
    expect(within(row).getByRole('link', { name: /Open report/ })).toHaveAttribute('href', '/app/ielts/done/report')
  })

  it('has no accessibility violations', async () => {
    const { container } = renderAt('/app/ielts')
    await screen.findByRole('button', { name: 'Start the mock test' })
    expect(await a11yViolations(container)).toEqual([])
  })
})

describe('ExamRoomPage', () => {
  it('shows the current question and nothing about later ones', async () => {
    renderAt('/app/ielts/test-1')
    expect(await screen.findByRole('heading', { name: 'Where is your hometown?' })).toBeInTheDocument()
    expect(screen.getByTestId('exam-phase')).toHaveTextContent('Part 1, question 1 of 8')
    expect(screen.getByRole('timer')).toBeInTheDocument()
  })

  it('records an answer, sends it for this question and moves to the next', async () => {
    api.uploadAnswer.mockResolvedValue(
      view({ question: { seq: 2, part: 1, text: 'Do you work or study?', seconds_allowed: 60 }, progress: { part1_total: 8, part1_done: 1, part3_total: 5, part3_done: 0 } }),
    )
    const user = userEvent.setup()
    renderAt('/app/ielts/test-1')
    await user.click(await screen.findByRole('button', { name: 'Start answering' }))
    expect(recorder.start).toHaveBeenCalledOnce()
    await user.click(await screen.findByRole('button', { name: 'I have finished my answer' }))
    await waitFor(() => expect(api.uploadAnswer).toHaveBeenCalledOnce())
    const [testId, seq, blob] = api.uploadAnswer.mock.calls[0] as [string, number, Blob]
    expect([testId, seq, blob.type]).toEqual(['test-1', 1, 'audio/webm'])
    expect(await screen.findByRole('heading', { name: 'Do you work or study?' })).toBeInTheDocument()
    expect(screen.getByTestId('exam-phase')).toHaveTextContent('question 2 of 8')
  })

  it('keeps the recording when the upload fails and lets the learner send it again', async () => {
    api.uploadAnswer.mockRejectedValueOnce({ message: 'Network Error' }).mockResolvedValueOnce(view({ question: { seq: 2, part: 1, text: 'Next question?', seconds_allowed: 60 } }))
    const user = userEvent.setup()
    renderAt('/app/ielts/test-1')
    await user.click(await screen.findByRole('button', { name: 'Start answering' }))
    await user.click(await screen.findByRole('button', { name: 'I have finished my answer' }))
    const retry = await screen.findByRole('button', { name: 'Send it again' })
    expect(screen.getByText(/recorded but could not be sent/)).toBeInTheDocument()
    await user.click(retry)
    expect(await screen.findByRole('heading', { name: 'Next question?' })).toBeInTheDocument()
    expect(api.uploadAnswer).toHaveBeenCalledTimes(2)
    expect(recorder.start).toHaveBeenCalledOnce() // it was sent again, not recorded again
  })

  it('tells the learner when the server has already moved on without their answer', async () => {
    api.uploadAnswer.mockRejectedValue({ response: { status: 409, data: { error: { code: 'too_late', message: 'Time for that question has run out.', details: {} } } } })
    api.getTest.mockResolvedValueOnce(view()).mockResolvedValue(view({ question: { seq: 3, part: 1, text: 'A later question?', seconds_allowed: 60 } }))
    const user = userEvent.setup()
    renderAt('/app/ielts/test-1')
    await user.click(await screen.findByRole('button', { name: 'Start answering' }))
    await user.click(await screen.findByRole('button', { name: 'I have finished my answer' }))
    expect(await screen.findByText(/Time ran out for that question/)).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'A later question?' })).toBeInTheDocument()
  })

  it('shows the cue card and a notes pad during preparation, and starts speaking on request', async () => {
    const card = { topic: 'places', prompt: 'Describe a place you like to visit.', bullet_points: ['where it is', 'what you do there'], closing_prompt: 'and explain why you like it.' }
    api.getTest.mockResolvedValue(view({ phase: 'part2_prep', question: null, cue_card: card, can_start_speaking: true, progress: { part1_total: 8, part1_done: 8, part3_total: 5, part3_done: 0 } }))
    api.beginSpeaking.mockResolvedValue(view({ phase: 'part2_speaking', question: { seq: 9, part: 2, text: card.prompt, seconds_allowed: 120 }, cue_card: card }))
    const user = userEvent.setup()
    renderAt('/app/ielts/test-1')
    expect(await screen.findByText('Describe a place you like to visit.')).toBeInTheDocument()
    expect(screen.getByLabelText('Your notes')).toBeInTheDocument()
    expect(screen.getByText('what you do there')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'I am ready, start speaking' }))
    expect(await screen.findByTestId('exam-phase')).toHaveTextContent('Part 2, speaking')
    expect(api.beginSpeaking).toHaveBeenCalledWith('test-1')
  })

  it('goes to the report when the test has finished', async () => {
    api.getTest.mockResolvedValue(view({ phase: 'processing', question: null }))
    renderAt('/app/ielts/test-1')
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/app/ielts/test-1/report'))
  })

  it('explains that a left test has no report', async () => {
    api.getTest.mockResolvedValue(view({ phase: 'abandoned', question: null }))
    renderAt('/app/ielts/test-1')
    expect(await screen.findByText(/there is no report/)).toBeInTheDocument()
  })

  it('asks before leaving, and says what that costs', async () => {
    api.leaveTest.mockResolvedValue(view({ phase: 'abandoned', question: null }))
    const user = userEvent.setup()
    renderAt('/app/ielts/test-1')
    await user.click(await screen.findByRole('button', { name: 'Leave the test' }))
    expect(screen.getByText(/will not be given back/)).toBeInTheDocument()
    expect(api.leaveTest).not.toHaveBeenCalled()
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Leave the test' }))
    await waitFor(() => expect(api.leaveTest).toHaveBeenCalledWith('test-1'))
  })

  it('has no accessibility violations while answering or preparing', async () => {
    const { container, unmount } = renderAt('/app/ielts/test-1')
    await screen.findByRole('heading', { name: 'Where is your hometown?' })
    expect(await a11yViolations(container)).toEqual([])
    unmount()
    const card = { topic: 't', prompt: 'Describe a place.', bullet_points: ['where'], closing_prompt: 'and why.' }
    api.getTest.mockResolvedValue(view({ phase: 'part2_prep', question: null, cue_card: card, can_start_speaking: true }))
    const second = renderAt('/app/ielts/test-1')
    await screen.findByLabelText('Your notes')
    expect(await a11yViolations(second.container)).toEqual([])
  })
})

describe('ReportPage', () => {
  it('shows the estimate with its label, how it was made, and that pronunciation was not assessed', async () => {
    renderAt('/app/ielts/test-1/report')
    expect(await screen.findByLabelText('Estimated overall band 6.0')).toBeInTheDocument()
    expect(screen.getByText('Estimated from 3 of 4 criteria')).toBeInTheDocument()
    expect(screen.getAllByText(/AI-generated practice estimate — not an official IELTS score/).length).toBeGreaterThan(1)
    expect(screen.getByRole('heading', { name: 'Pronunciation: not assessed' })).toBeInTheDocument()
    expect(screen.getByText(/have not yet been checked against ratings from qualified IELTS examiners/)).toBeInTheDocument()
    expect(screen.getByText('Pronunciation is not assessed yet.')).toBeInTheDocument()
  })

  it('shows evidence quotes, exactly three priorities and the transcripts', async () => {
    renderAt('/app/ielts/test-1/report')
    expect((await screen.findAllByText('I usually go to the market')).length).toBeGreaterThan(0)
    const priorities = screen.getByRole('heading', { name: 'Your three priorities' }).closest('section')!
    expect(within(priorities).getAllByRole('listitem')).toHaveLength(3)
    expect(screen.getByText('I live in a small town.')).toBeInTheDocument()
    expect(screen.getByText('No answer was recorded in time.')).toBeInTheDocument()
  })

  it('labels measured numbers as counts and not scores, and does not invent missing ones', async () => {
    const missing = structuredClone(READY)
    missing.evaluation!.signals.fluency.words_per_minute = null
    api.getReport.mockResolvedValue(missing)
    renderAt('/app/ielts/test-1/report')
    expect(await screen.findByText(/They are not scores/)).toBeInTheDocument()
    expect(screen.getAllByText('not measured').length).toBeGreaterThan(0)
  })

  it('plays a recording only after the learner asks, and can delete it', async () => {
    api.fetchAudio.mockResolvedValue(new Blob(['x'], { type: 'audio/webm' }))
    api.deleteAudio.mockResolvedValue(undefined)
    URL.createObjectURL = vi.fn(() => 'blob:fake')
    URL.revokeObjectURL = vi.fn()
    const user = userEvent.setup()
    renderAt('/app/ielts/test-1/report')
    await screen.findByLabelText('Estimated overall band 6.0')
    expect(api.fetchAudio).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: /Play my recording/ }))
    await waitFor(() => expect(api.fetchAudio).toHaveBeenCalledWith('test-1', 1))
    await user.click(screen.getByRole('button', { name: 'Delete this recording' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete recording' }))
    await waitFor(() => expect(api.deleteAudio).toHaveBeenCalledWith('test-1', 1))
  })

  it('waits while the report is being made', async () => {
    api.getReport.mockResolvedValue({ ...READY, status: 'processing', phase: 'processing', evaluation: null })
    renderAt('/app/ielts/test-1/report')
    expect(await screen.findByText(/Preparing your report/)).toBeInTheDocument()
  })

  it('shows why there is no report, in the words from the server', async () => {
    api.getReport.mockResolvedValue({ ...READY, status: 'failed', phase: 'failed', evaluation: null, error: { code: 'too_little_speech', message: 'There was too little speech to give a score.' } })
    renderAt('/app/ielts/test-1/report')
    expect(await screen.findByText('There was too little speech to give a score.')).toBeInTheDocument()
    expect(screen.queryByText('Estimated overall band')).not.toBeInTheDocument()
  })

  it('has no accessibility violations', async () => {
    const { container } = renderAt('/app/ielts/test-1/report')
    await screen.findByLabelText('Estimated overall band 6.0')
    expect(await a11yViolations(container)).toEqual([])
  })
})
