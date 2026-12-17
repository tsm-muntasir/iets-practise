import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { a11yViolations } from '../../test/a11y'
import { LocationProbe, makeUser } from '../../test/helpers'
import type { TutorMessage, TutorReportResponse, TutorSession, TutorStatus } from '../../types/tutor'
import { TutorFeedbackPage } from './TutorFeedbackPage'
import { TutorHomePage } from './TutorHomePage'
import { TutorRoomPage } from './TutorRoomPage'

const api = vi.hoisted(() => ({
  fetchTutorStatus: vi.fn(),
  fetchModes: vi.fn(),
  startSession: vi.fn(),
  listSessions: vi.fn(),
  getSession: vi.fn(),
  deleteSession: vi.fn(),
  sendText: vi.fn(),
  sendAudio: vi.fn(),
  endSession: vi.fn(),
  getFeedback: vi.fn(),
  fetchSpeech: vi.fn(),
}))
const recorder = vi.hoisted(() => ({ prepare: vi.fn(), start: vi.fn(), stop: vi.fn(), release: vi.fn() }))
const player = vi.hoisted(() => ({ play: vi.fn(), pause: vi.fn() }))

vi.mock('../../services/tutorApi', () => api)
vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ user: makeUser({ email_verified: true }) }) }))
vi.mock('../../hooks/useRecorder', () => ({
  browserCapability: () => ({ ok: true, error: null }),
  useMicLevel: () => 0,
  useRecorder: () => ({ status: 'ready', error: null, stream: null, ...recorder }),
}))

class FakeAudio {
  onended: (() => void) | null = null
  play = player.play
  pause = player.pause
}

const MODES = [
  { id: 'casual', label: 'Casual chat', description: 'Relaxed conversation.' },
  { id: 'travel', label: 'Travel', description: 'Planning trips.' },
  { id: 'debate', label: 'Debate', description: 'Give and defend opinions.' },
]

const STATUS: TutorStatus = { available: true, voice_input: true, voice_output: true, missing: [], max_turns: 40, max_text_chars: 1000 }

const message = (seq: number, role: 'user' | 'assistant', content: string, over: Partial<TutorMessage> = {}): TutorMessage => ({
  seq,
  role,
  content,
  input_mode: role === 'user' ? 'text' : null,
  corrections: [],
  created_at: '2026-12-16T10:00:00Z',
  ...over,
})

function session(over: Partial<TutorSession> = {}): TutorSession {
  return {
    id: 's1',
    mode: 'casual',
    topic: null,
    level: 'B1',
    feedback_mode: 'natural',
    accent: 'en-GB',
    status: 'active',
    user_turns: 0,
    turns_left: 40,
    report_status: 'none',
    started_at: '2026-12-16T10:00:00Z',
    ended_at: null,
    messages: [message(1, 'assistant', 'Hello! What did you do at the weekend?')],
    ...over,
  }
}

const FEEDBACK: TutorReportResponse = {
  session_id: 's1',
  status: 'ready',
  session_status: 'ended',
  user_turns: 5,
  error: null,
  report: {
    disclaimer: 'AI-generated feedback. It can contain mistakes, so check anything that surprises you.',
    summary: 'You talked about your week with growing confidence.',
    strengths: ['You kept the conversation going.'],
    recurring_errors: [{ said: 'he go to work', better: 'he goes to work', explanation: 'Add -s with he or she.' }],
    vocabulary_suggestions: [],
    useful_phrases: ['I am looking forward to it'],
    next_steps: [
      { title: 'Past tense', how_to_practise: 'Tell yesterday’s story aloud.' },
      { title: 'Linking words', how_to_practise: 'Use because and although.' },
      { title: 'Longer answers', how_to_practise: 'Add a reason and an example.' },
    ],
    encouragement: 'Good work. Keep talking.',
    examples_dropped: 0,
  },
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/app/tutor" element={<TutorHomePage />} />
        <Route path="/app/tutor/:sessionId" element={<TutorRoomPage />} />
        <Route path="/app/tutor/:sessionId/feedback" element={<TutorFeedbackPage />} />
      </Routes>
      <LocationProbe />
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.stubGlobal('Audio', FakeAudio)
  URL.createObjectURL = vi.fn(() => 'blob:fake')
  URL.revokeObjectURL = vi.fn()
  api.fetchTutorStatus.mockResolvedValue(STATUS)
  api.fetchModes.mockResolvedValue(MODES)
  api.listSessions.mockResolvedValue([])
  api.getSession.mockResolvedValue(session())
  api.getFeedback.mockResolvedValue(FEEDBACK)
  api.fetchSpeech.mockResolvedValue(new Blob(['x'], { type: 'audio/mpeg' }))
  recorder.prepare.mockResolvedValue(true)
  recorder.start.mockResolvedValue(true)
  recorder.stop.mockResolvedValue({ blob: new Blob(['audio'], { type: 'audio/webm' }), durationMs: 4000 })
  player.play.mockResolvedValue(undefined)
})

describe('TutorHomePage', () => {
  it('explains when the tutor cannot run and keeps the start button off', async () => {
    api.fetchTutorStatus.mockResolvedValue({ ...STATUS, available: false, missing: ['ai_model'] })
    renderAt('/app/tutor')
    expect(await screen.findByText(/needs the AI model, and that is not set up/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Start the conversation' })).toBeDisabled()
  })

  it('offers every mode from the server and says when speaking is not switched on', async () => {
    api.fetchTutorStatus.mockResolvedValue({ ...STATUS, voice_input: false })
    renderAt('/app/tutor')
    for (const m of MODES) expect(await screen.findByLabelText(new RegExp(m.label))).toBeInTheDocument()
    expect(screen.getByText(/Speaking to the tutor is not switched on yet/)).toBeInTheDocument()
  })

  it('starts with the chosen options and opens the conversation', async () => {
    api.startSession.mockResolvedValue(session({ id: 'new-one' }))
    const user = userEvent.setup()
    renderAt('/app/tutor')
    await user.click(await screen.findByLabelText(/Travel/))
    await user.type(screen.getByLabelText(/A topic, if you have one/), '  a trip to Japan ')
    await user.click(screen.getByLabelText(/Instant corrections/))
    await user.selectOptions(screen.getByLabelText('Level'), 'B2')
    await user.click(screen.getByRole('button', { name: 'Start the conversation' }))
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/app/tutor/new-one'))
    expect(api.startSession).toHaveBeenCalledWith({ mode: 'travel', topic: 'a trip to Japan', feedback_mode: 'instant', level: 'B2' })
  })

  it('shows the server message and a way back when a conversation is already open', async () => {
    api.startSession.mockRejectedValue({
      response: { status: 409, data: { error: { code: 'too_many_sessions', message: 'You already have a conversation open.', details: { session_ids: ['old-1'] } } } },
    })
    const user = userEvent.setup()
    renderAt('/app/tutor')
    await user.click(await screen.findByRole('button', { name: 'Start the conversation' }))
    expect(await screen.findByText(/You already have a conversation open/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go back to your conversation' })).toHaveAttribute('href', '/app/tutor/old-1')
  })

  it('sends a learner with an open conversation back to it instead of offering a new one', async () => {
    api.listSessions.mockResolvedValue([session({ id: 'open-1' })])
    renderAt('/app/tutor')
    expect((await screen.findAllByRole('link', { name: /Go back to your conversation/ }))[0]).toHaveAttribute('href', '/app/tutor/open-1')
    expect(screen.queryByRole('button', { name: 'Start the conversation' })).not.toBeInTheDocument()
  })

  it('lists past conversations with what happened to each', async () => {
    api.listSessions.mockResolvedValue([
      session({ id: 'done', status: 'ended', report_status: 'ready', mode: 'debate', topic: 'remote work' }),
    ])
    renderAt('/app/tutor')
    const row = (await screen.findByText('Feedback ready')).closest('tr')!
    expect(within(row).getByText('Debate')).toBeInTheDocument()
    expect(within(row).getByText('remote work')).toBeInTheDocument()
  })

  it('has no accessibility violations', async () => {
    const { container } = renderAt('/app/tutor')
    await screen.findByRole('button', { name: 'Start the conversation' })
    expect(await a11yViolations(container)).toEqual([])
  })
})

describe('TutorRoomPage', () => {
  it('shows the conversation so far as a labelled log', async () => {
    renderAt('/app/tutor/s1')
    const log = await screen.findByRole('log', { name: 'Conversation' })
    expect(within(log).getByText('Hello! What did you do at the weekend?')).toBeInTheDocument()
    expect(within(log).getByText('Tutor')).toBeInTheDocument()
  })

  it('sends a typed answer, shows the reply, and clears the box', async () => {
    api.sendText.mockResolvedValue({
      user_message: message(2, 'user', 'I played football.'),
      reply: message(3, 'assistant', 'Nice! Who won?'),
      turns_left: 39,
      dropped_corrections: 0,
    })
    const user = userEvent.setup()
    renderAt('/app/tutor/s1')
    const box = await screen.findByLabelText('Your answer')
    await user.type(box, 'I played football.')
    await user.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Nice! Who won?')).toBeInTheDocument()
    expect(api.sendText).toHaveBeenCalledWith('s1', 'I played football.')
    expect(box).toHaveValue('')
  })

  it('shows corrections under what the learner said when the tutor gave them', async () => {
    api.sendText.mockResolvedValue({
      user_message: message(2, 'user', 'Yesterday I go home.', { corrections: [{ said: 'I go', better: 'I went', explanation: 'Past tense.' }] }),
      reply: message(3, 'assistant', 'And then?'),
      turns_left: 39,
      dropped_corrections: 0,
    })
    const user = userEvent.setup()
    renderAt('/app/tutor/s1')
    await user.type(await screen.findByLabelText('Your answer'), 'Yesterday I go home.')
    await user.click(screen.getByRole('button', { name: 'Send' }))
    const item = (await screen.findByText('I went')).closest('li')!
    expect(within(item).getByText('I go')).toBeInTheDocument()
    expect(within(item).getByText(/Past tense/)).toBeInTheDocument()
  })

  it('keeps the words and shows the server message when a turn fails', async () => {
    api.sendText.mockRejectedValue({ response: { status: 402, data: { error: { code: 'quota_exceeded', message: 'You have used your allowance for now.', details: {} } } } })
    const user = userEvent.setup()
    renderAt('/app/tutor/s1')
    const box = await screen.findByLabelText('Your answer')
    await user.type(box, 'Hello again')
    await user.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('You have used your allowance for now.')).toBeInTheDocument()
    expect(box).toHaveValue('Hello again')
  })

  it('records, stops and sends spoken answers, and labels them as heard by speech recognition', async () => {
    api.sendAudio.mockResolvedValue({
      user_message: message(2, 'user', 'I like the market.', { input_mode: 'voice' }),
      reply: message(3, 'assistant', 'What do you buy there?'),
      turns_left: 39,
      dropped_corrections: 0,
    })
    const user = userEvent.setup()
    renderAt('/app/tutor/s1')
    await user.click(await screen.findByRole('button', { name: 'Speak your answer' }))
    expect(recorder.start).toHaveBeenCalledOnce()
    await user.click(await screen.findByRole('button', { name: 'Stop and send' }))
    expect(await screen.findByText('What do you buy there?')).toBeInTheDocument()
    const [id, blob] = api.sendAudio.mock.calls[0] as [string, Blob]
    expect([id, blob.type]).toEqual(['s1', 'audio/webm'])
    expect(screen.getByText(/spoken, as we heard it/)).toBeInTheDocument()
  })

  it('tells the learner to type when speaking is not switched on', async () => {
    api.fetchTutorStatus.mockResolvedValue({ ...STATUS, voice_input: false, voice_output: false })
    renderAt('/app/tutor/s1')
    expect(await screen.findByText(/Speaking is not switched on yet, so type your answers/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Speak your answer' })).not.toBeInTheDocument()
  })

  it('plays a reply only when asked, and explains when the voice is unavailable', async () => {
    api.fetchSpeech.mockRejectedValueOnce({ response: { status: 503, data: { error: { code: 'tutor_unavailable', message: 'x', details: {} } } } })
    const user = userEvent.setup()
    renderAt('/app/tutor/s1')
    await user.click(await screen.findByRole('button', { name: /Listen/ }))
    expect(await screen.findByText(/voice is not available right now/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Listen/ }))
    await waitFor(() => expect(player.play).toHaveBeenCalled())
    expect(api.fetchSpeech).toHaveBeenCalledWith('s1', 1)
  })

  it('reads a new reply aloud by itself, unless the learner turns that off', async () => {
    api.sendText.mockResolvedValue({
      user_message: message(2, 'user', 'Hi there.'),
      reply: message(3, 'assistant', 'Hello again.'),
      turns_left: 39,
      dropped_corrections: 0,
    })
    const user = userEvent.setup()
    renderAt('/app/tutor/s1')
    await user.type(await screen.findByLabelText('Your answer'), 'Hi there.')
    await user.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(api.fetchSpeech).toHaveBeenCalledWith('s1', 3))
    api.fetchSpeech.mockClear()
    await user.click(screen.getByLabelText(/Read the tutor’s replies aloud/))
    await user.type(screen.getByLabelText('Your answer'), 'And again.')
    await user.click(screen.getByRole('button', { name: 'Send' }))
    await screen.findAllByText('Hello again.')
    expect(api.fetchSpeech).not.toHaveBeenCalled()
  })

  it('warns when the turn limit is close', async () => {
    api.getSession.mockResolvedValue(session({ turns_left: 3 }))
    renderAt('/app/tutor/s1')
    expect(await screen.findByText('3 turns left in this conversation.')).toBeInTheDocument()
  })

  it('asks before ending, then goes to the feedback', async () => {
    api.endSession.mockResolvedValue(session({ status: 'ended', report_status: 'pending', user_turns: 5 }))
    const user = userEvent.setup()
    renderAt('/app/tutor/s1')
    await user.click(await screen.findByRole('button', { name: 'End the conversation' }))
    expect(api.endSession).not.toHaveBeenCalled()
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'End it' }))
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/app/tutor/s1/feedback'))
  })

  it('says a very short conversation has no written feedback', async () => {
    api.endSession.mockResolvedValue(session({ status: 'ended', report_status: 'none', user_turns: 1 }))
    const user = userEvent.setup()
    renderAt('/app/tutor/s1')
    await user.click(await screen.findByRole('button', { name: 'End the conversation' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'End it' }))
    expect(await screen.findByText(/too short for written feedback/)).toBeInTheDocument()
  })

  it('shows an ended conversation as read-only with a link to its feedback', async () => {
    api.getSession.mockResolvedValue(session({ status: 'ended', report_status: 'ready' }))
    renderAt('/app/tutor/s1')
    expect(await screen.findByRole('link', { name: 'See your feedback' })).toHaveAttribute('href', '/app/tutor/s1/feedback')
    expect(screen.queryByLabelText('Your answer')).not.toBeInTheDocument()
  })

  it('deletes an ended conversation after confirming', async () => {
    api.getSession.mockResolvedValue(session({ status: 'ended' }))
    api.deleteSession.mockResolvedValue(undefined)
    const user = userEvent.setup()
    renderAt('/app/tutor/s1')
    await user.click(await screen.findByRole('button', { name: 'Delete this conversation' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete it' }))
    await waitFor(() => expect(api.deleteSession).toHaveBeenCalledWith('s1'))
  })

  it('has no accessibility violations', async () => {
    api.getSession.mockResolvedValue(
      session({ feedback_mode: 'instant', messages: [message(1, 'assistant', 'Hello!'), message(2, 'user', 'I go home.', { corrections: [{ said: 'I go', better: 'I went', explanation: 'Past.' }] }), message(3, 'assistant', 'Why?')] }),
    )
    const { container } = renderAt('/app/tutor/s1')
    await screen.findByLabelText('Your answer')
    expect(await a11yViolations(container)).toEqual([])
  })
})

describe('TutorFeedbackPage', () => {
  it('shows feedback and no score', async () => {
    renderAt('/app/tutor/s1/feedback')
    expect(await screen.findByText(/AI-generated feedback/)).toBeInTheDocument()
    expect(screen.getByText('he go to work')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Your next three steps' }).closest('section')!.querySelectorAll('li')).toHaveLength(3)
    expect(screen.queryByText(/band/i)).not.toBeInTheDocument()
  })

  it('waits while the feedback is being made', async () => {
    api.getFeedback.mockResolvedValue({ ...FEEDBACK, status: 'processing', report: null })
    renderAt('/app/tutor/s1/feedback')
    expect(await screen.findByText(/Preparing your feedback/)).toBeInTheDocument()
  })

  it('says why there is none, in the server’s words', async () => {
    api.getFeedback.mockResolvedValue({ ...FEEDBACK, status: 'none', report: null, error: { code: 'too_short', message: 'That conversation was too short for written feedback.' } })
    renderAt('/app/tutor/s1/feedback')
    expect(await screen.findByText(/too short for written feedback/)).toBeInTheDocument()
  })

  it('reports a failure without pretending there is feedback', async () => {
    api.getFeedback.mockResolvedValue({ ...FEEDBACK, status: 'failed', report: null, error: { code: 'provider_timeout', message: 'The feedback could not be produced.' } })
    renderAt('/app/tutor/s1/feedback')
    expect(await screen.findByText('The feedback could not be produced.')).toBeInTheDocument()
  })

  it('has no accessibility violations', async () => {
    const { container } = renderAt('/app/tutor/s1/feedback')
    await screen.findByText(/AI-generated feedback/)
    expect(await a11yViolations(container)).toEqual([])
  })
})
