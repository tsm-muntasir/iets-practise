import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { BarChart } from '../../components/charts/BarChart'
import { LineChart } from '../../components/charts/LineChart'
import { a11yViolations } from '../../test/a11y'
import type { Comparison, History, HistoryItem, Overview, Progress, Report } from '../../types/analytics'
import { AnalyticsPage } from './AnalyticsPage'
import { HistoryPage } from './HistoryPage'

const api = vi.hoisted(() => ({ fetchOverview: vi.fn(), fetchProgress: vi.fn(), fetchReport: vi.fn(), fetchHistory: vi.fn(), fetchComparison: vi.fn() }))
vi.mock('../../services/analyticsApi', () => api)

const LABEL = 'AI-generated practice estimate — not an official IELTS score.'

const OVERVIEW: Overview = {
  history_days: null,
  timezone: 'UTC',
  measured: {
    streak: { current: 3, longest: 5, active_today: true, days_this_week: 3 },
    practice_days: 14,
    speaking_minutes: 95.5,
    sessions: 9,
    mock_tests: 2,
    tutor_conversations: 7,
    words_in_notebook: 40,
    words_learned: 6,
  },
  estimated: {
    score_label: LABEL,
    latest_overall: 6.5,
    latest_date: '2026-12-15',
    criteria: { fluency_coherence: 7, lexical_resource: 6, grammar_range_accuracy: 6.5 },
    rubric_version: 'r1',
    scoring_method: 'm1',
    target_band: 7,
    progress_to_target: 0.5,
    mock_tests_scored: 2,
    series_count: 1,
  },
  recommendations: [
    { kind: 'criterion', title: 'Work on lexical resource', reason: 'In your latest mock test this was your lowest estimated band (6.0, against 7.0 for your best).', path: '/app/vocabulary', estimated: true },
    { kind: 'vocabulary', title: 'Review your words', reason: '4 words are due.', path: '/app/vocabulary', estimated: false },
  ],
}

const EMPTY_OVERVIEW: Overview = {
  ...OVERVIEW,
  measured: { ...OVERVIEW.measured, streak: { current: 0, longest: 0, active_today: false, days_this_week: 0 }, practice_days: 0, speaking_minutes: 0, sessions: 0, mock_tests: 0, tutor_conversations: 0, words_in_notebook: 0, words_learned: 0 },
  estimated: { ...OVERVIEW.estimated, latest_overall: null, latest_date: null, criteria: {}, progress_to_target: null, mock_tests_scored: 0, series_count: 0, target_band: null },
  recommendations: [],
}

const progress = (over: Partial<Progress['estimated']> = {}, measured: Partial<Progress['measured']> = {}): Progress => ({
  history_days: null,
  window_start: null,
  weeks: ['2026-11-30', '2026-12-07', '2026-12-14'],
  measured: {
    speaking_minutes: [0, 20, 15],
    practice_days: [0, 3, 2],
    mock_tests: [0, 1, 1],
    tutor_conversations: [0, 2, 1],
    words_added: [0, 5, 3],
    word_reviews: [0, 10, 6],
    mistakes: [0, 4, 2],
    words_in_notebook: [30, 35, 38],
    mock_signals: [
      { id: 'a', date: '2026-12-08', words_per_minute: 110, fillers_per_100_words: 2, word_count: 300 },
      { id: 'b', date: '2026-12-15', words_per_minute: 121, fillers_per_100_words: 1.5, word_count: 360 },
    ],
    ...measured,
  },
  estimated: {
    score_label: LABEL,
    target_band: 7,
    series: [
      { rubric_version: 'r1', scoring_method: 'm1', points: [{ id: 'a', date: '2026-12-08', overall: 6, criteria: {} }, { id: 'b', date: '2026-12-15', overall: 6.5, criteria: {} }] },
    ],
    ...over,
  },
})

const REPORT: Report = {
  kind: 'weekly',
  start: '2026-12-14',
  end: '2026-12-20',
  previous_start: '2026-12-07',
  previous_end: '2026-12-13',
  partial_by_plan: false,
  history_days: null,
  measured: {
    current: { practice_days: 2, speaking_minutes: 30, sessions: 2, mock_tests: 1, tutor_conversations: 1, words_added: 3, word_reviews: 6, mistakes: 2 },
    previous: { practice_days: 3, speaking_minutes: 10, sessions: 1, mock_tests: 0, tutor_conversations: 1, words_added: 5, word_reviews: 10, mistakes: 4 },
    change: { practice_days: -1, speaking_minutes: 20, sessions: 1, words_added: -2, word_reviews: -4, mistakes: -2 },
    top_mistake: { category: 'tense', label: 'Verb tenses', count: 2 },
  },
  estimated: {
    score_label: LABEL,
    mock_tests: [{ id: 'b', date: '2026-12-15', overall: 6.5, criteria: { fluency_coherence: 7 }, rubric_version: 'r1', scoring_method: 'm1' }],
    methods_in_period: 1,
  },
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/app/analytics" element={<AnalyticsPage />} />
        <Route path="/app/history" element={<HistoryPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  api.fetchOverview.mockResolvedValue(OVERVIEW)
  api.fetchProgress.mockResolvedValue(progress())
  api.fetchReport.mockResolvedValue(REPORT)
})

describe('BarChart', () => {
  it('draws bars, names the kind of value, and offers the numbers as a table', () => {
    render(<BarChart title="Minutes spoken" kind="Measured" unit="minutes" labels={['1 Dec', '8 Dec']} values={[10, 25]} />)
    expect(screen.getByRole('img', { name: /Minutes spoken: 2 values, latest 25 minutes/ })).toBeInTheDocument()
    expect(screen.getByText('Measured')).toBeInTheDocument()
    expect(screen.getByRole('table', { name: 'Minutes spoken, as numbers', hidden: true })).toBeInTheDocument()
  })
  it('says there is nothing to show instead of drawing an empty frame', () => {
    render(<BarChart title="Minutes spoken" kind="Measured" unit="minutes" labels={['1 Dec']} values={[0]} />)
    expect(screen.getByText('Nothing to show yet.')).toBeInTheDocument()
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })
  it('copes with a single value', async () => {
    const { container } = render(<BarChart title="Days" kind="Measured" unit="days" labels={['1 Dec']} values={[3]} />)
    expect(container.querySelectorAll('rect').length).toBe(1)
    expect(await a11yViolations(container)).toEqual([])
  })
})

describe('LineChart', () => {
  it('draws each line on its own and lists them in a legend', () => {
    const { container } = render(
      <LineChart
        title="Estimated overall band over time"
        kind="Estimated"
        unit="band"
        bands
        lines={[
          { label: 'Method 1', points: [{ date: '2026-11-01', value: 5.5 }, { date: '2026-11-15', value: 6 }] },
          { label: 'Method 2', points: [{ date: '2026-12-01', value: 7 }, { date: '2026-12-10', value: 7.5 }] },
        ]}
      />,
    )
    expect(container.querySelectorAll('path').length).toBe(2) // two separate lines, never one joined across the break
    expect(screen.getAllByText('Method 1').length).toBe(3) // the legend, and its two rows in the table
    expect(screen.getByText('Estimated')).toBeInTheDocument()
  })
  it('shows one score as a single point without crashing', async () => {
    const { container } = render(
      <LineChart title="Band" kind="Estimated" unit="band" bands lines={[{ label: 'Overall band', points: [{ date: '2026-12-01', value: 6 }] }]} />,
    )
    expect(container.querySelectorAll('circle').length).toBe(1)
    expect(await a11yViolations(container)).toEqual([])
  })
  it('says there is nothing to show without any data', () => {
    render(<LineChart title="Band" kind="Estimated" unit="band" bands lines={[]} />)
    expect(screen.getByText('Nothing to show yet.')).toBeInTheDocument()
  })
})

describe('AnalyticsPage', () => {
  it('keeps what was measured apart from what was estimated, and labels the estimates', async () => {
    renderAt('/app/analytics')
    const did = (await screen.findByRole('heading', { name: 'What you did' })).closest('section')!
    expect(within(did).getByText(/Measured/)).toBeInTheDocument()
    expect(within(did).getByText('95.5')).toBeInTheDocument()
    const level = screen.getByRole('heading', { name: 'Your estimated level' }).closest('section')!
    expect(within(level).getByText(LABEL)).toBeInTheDocument()
    expect(within(level).getByText('6.5')).toBeInTheDocument()
    expect(within(level).getByRole('progressbar', { name: /progress to your target/ })).toHaveAttribute('aria-valuenow', '50')
  })

  it('shows six charts, each marked estimated or measured', async () => {
    renderAt('/app/analytics')
    await screen.findByRole('heading', { name: 'Charts' })
    expect(screen.getAllByRole('figure').length).toBe(6)
    expect(screen.getAllByText('Estimated').length).toBe(2)
    expect(screen.getAllByText('Measured').length).toBeGreaterThanOrEqual(4)
  })

  it('does not draw a trend across a change of scoring method, and says why', async () => {
    api.fetchProgress.mockResolvedValue(
      progress({
        series: [
          { rubric_version: 'r1', scoring_method: 'm1', points: [{ id: 'a', date: '2026-11-01', overall: 5.5, criteria: {} }] },
          { rubric_version: 'r1', scoring_method: 'm2', points: [{ id: 'b', date: '2026-12-01', overall: 7, criteria: {} }] },
        ],
      }),
    )
    renderAt('/app/analytics')
    expect(await screen.findByText(/The way scores are made changed on 1 Dec/)).toBeInTheDocument()
    expect(screen.getByText(/should not be compared/)).toBeInTheDocument()
  })

  it('welcomes a new learner with zeros and empty charts, not errors or invented numbers', async () => {
    api.fetchOverview.mockResolvedValue(EMPTY_OVERVIEW)
    api.fetchProgress.mockResolvedValue(
      progress({ series: [] }, { speaking_minutes: [0, 0, 0], practice_days: [0, 0, 0], words_in_notebook: [0, 0, 0], mock_signals: [] }),
    )
    renderAt('/app/analytics')
    expect(await screen.findByText(/No scored mock test yet/)).toBeInTheDocument()
    expect(screen.getAllByText('Nothing to show yet.').length).toBeGreaterThanOrEqual(5)
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()
  })

  it('marks a recommendation that rests on an estimate', async () => {
    renderAt('/app/analytics')
    const item = (await screen.findByText('Work on lexical resource')).closest('li')!
    expect(within(item).getByText('Based on an estimate')).toBeInTheDocument()
    const other = screen.getByText('Review your words').closest('li')!
    expect(within(other).queryByText('Based on an estimate')).not.toBeInTheDocument()
  })

  it('tells a learner whose plan limits history what they are not seeing', async () => {
    api.fetchOverview.mockResolvedValue({ ...OVERVIEW, history_days: 7 })
    api.fetchProgress.mockResolvedValue({ ...progress(), history_days: 7, window_start: '2026-12-11' })
    renderAt('/app/analytics')
    expect(await screen.findByText(/shows the last 7 days of practice/)).toBeInTheDocument()
    expect(screen.getByText(/days from 2026-12-11 onwards/)).toBeInTheDocument()
  })

  it('shows the weekly report against the week before, and moves between periods', async () => {
    const user = userEvent.setup()
    renderAt('/app/analytics')
    expect(await screen.findByText('Week of 14 Dec')).toBeInTheDocument()
    expect(screen.getByText(/Minutes spoken: 30 \(\+20 minutes on the period before\)/)).toBeInTheDocument()
    expect(screen.getByText(/Most common: verb tenses \(2\)/)).toBeInTheDocument()
    expect(screen.getByText(/overall 6.5/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Earlier week/ }))
    await waitFor(() => expect(api.fetchReport).toHaveBeenLastCalledWith('weekly', '2026-12-07'))
    await user.click(screen.getByRole('button', { name: 'Monthly' }))
    await waitFor(() => expect(api.fetchReport).toHaveBeenLastCalledWith('monthly', null))
  })

  it('warns when one period holds scores from different methods', async () => {
    api.fetchReport.mockResolvedValue({ ...REPORT, estimated: { ...REPORT.estimated, methods_in_period: 2 } })
    renderAt('/app/analytics')
    expect(await screen.findByText(/different scoring methods/)).toBeInTheDocument()
  })

  it('has no accessibility violations', async () => {
    const { container } = renderAt('/app/analytics')
    await screen.findByText('Week of 14 Dec')
    expect(await a11yViolations(container)).toEqual([])
  })
})

const item = (over: Partial<HistoryItem>): HistoryItem => ({
  session_id: 's',
  kind: 'ielts_mock',
  date: '2026-12-15',
  started_at: '2026-12-15T10:00:00Z',
  status: 'completed',
  duration_seconds: 900,
  speaking_seconds: 600,
  test_id: 't1',
  report_status: 'ready',
  estimated_band: 6.5,
  band_basis: '3_of_4',
  tutor_session_id: null,
  mode: null,
  topic: null,
  ...over,
})

const HISTORY: History = {
  total: 3,
  offset: 0,
  history_days: null,
  score_label: LABEL,
  items: [
    item({ session_id: 'a', test_id: 't2', date: '2026-12-15', estimated_band: 7 }),
    item({ session_id: 'b', kind: 'tutor', test_id: null, estimated_band: null, band_basis: null, tutor_session_id: 'ts1', mode: 'job_interview', topic: 'a bank job', speaking_seconds: 300, date: '2026-12-10' }),
    item({ session_id: 'c', test_id: 't1', date: '2026-12-01', estimated_band: 6 }),
  ],
}

const COMPARISON: Comparison = {
  score_label: LABEL,
  older: { id: 't1', date: '2026-12-01', overall: 6, criteria: { fluency_coherence: 6 }, measured: {} },
  newer: { id: 't2', date: '2026-12-15', overall: 7, criteria: { fluency_coherence: 7 }, measured: {} },
  estimated: { comparable: true, reason: null, overall_change: 1, criteria_change: { fluency_coherence: 1 } },
  measured_change: { words_per_minute: 12.5, fillers_per_100_words: -1, word_count: null },
}

describe('HistoryPage', () => {
  beforeEach(() => api.fetchHistory.mockResolvedValue(HISTORY))

  it('lists sessions with what each was, and the label next to every estimated band', async () => {
    renderAt('/app/history')
    expect(await screen.findByText('Conversation: job interview')).toBeInTheDocument()
    expect(screen.getByText('a bank job')).toBeInTheDocument()
    expect(screen.getAllByText('Mock test').length).toBe(2)
    expect(screen.getByText('7.0')).toBeInTheDocument()
    expect(screen.getByText(/not an official IELTS score/)).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /Open report/ })[0]).toHaveAttribute('href', '/app/ielts/t2/report')
  })

  it('says when there is nothing, and explains a plan limit', async () => {
    api.fetchHistory.mockResolvedValue({ ...HISTORY, total: 0, items: [], history_days: 7 })
    renderAt('/app/history')
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
    expect(screen.getByText(/shows the last 7 days/)).toBeInTheDocument()
  })

  it('filters by kind and pages', async () => {
    api.fetchHistory.mockResolvedValue({ ...HISTORY, total: 45 })
    const user = userEvent.setup()
    renderAt('/app/history')
    await screen.findByText('Conversation: job interview')
    await user.click(screen.getByRole('button', { name: 'Older' }))
    await waitFor(() => expect(api.fetchHistory).toHaveBeenLastCalledWith(null, 20, 20))
    await user.selectOptions(screen.getByLabelText('Show'), 'tutor')
    await waitFor(() => expect(api.fetchHistory).toHaveBeenLastCalledWith('tutor', 0, 20))
  })

  it('compares two mock tests, only offers tests that have a band, and keeps measured and estimated apart', async () => {
    api.fetchComparison.mockResolvedValue(COMPARISON)
    const user = userEvent.setup()
    renderAt('/app/history')
    const compare = await screen.findByRole('button', { name: 'Compare the two selected tests' })
    expect(compare).toBeDisabled()
    expect(screen.getAllByRole('checkbox').length).toBe(2) // the conversation has no checkbox
    for (const box of screen.getAllByRole('checkbox')) await user.click(box)
    await user.click(compare)
    expect(api.fetchComparison).toHaveBeenCalledWith('t2', 't1')
    const card = (await screen.findByRole('heading', { name: 'Comparison' })).closest('section')!
    expect(within(card).getAllByText('+1').length).toBe(2) // overall, and the one criterion
    expect(within(card).getByText(/Speaking speed: \+12.5 words a minute/)).toBeInTheDocument()
    expect(within(card).getByText(/Words spoken: not available/)).toBeInTheDocument()
  })

  it('refuses to compare tests scored by different methods, and shows why', async () => {
    api.fetchComparison.mockResolvedValue({
      ...COMPARISON,
      estimated: { comparable: false, reason: 'These two were scored by different versions of the scoring method.', overall_change: null, criteria_change: {} },
    })
    const user = userEvent.setup()
    renderAt('/app/history')
    await screen.findByRole('button', { name: 'Compare the two selected tests' })
    for (const box of screen.getAllByRole('checkbox')) await user.click(box)
    await user.click(screen.getByRole('button', { name: 'Compare the two selected tests' }))
    expect(await screen.findByText(/different versions of the scoring method/)).toBeInTheDocument()
    expect(screen.queryByRole('table', { name: /Estimated band change/ })).not.toBeInTheDocument()
  })

  it('shows the server message when a comparison is not allowed', async () => {
    api.fetchComparison.mockRejectedValue({ response: { status: 403, data: { error: { code: 'history_limited', message: 'Your plan does not include history that far back.', details: {} } } } })
    const user = userEvent.setup()
    renderAt('/app/history')
    await screen.findByRole('button', { name: 'Compare the two selected tests' })
    for (const box of screen.getAllByRole('checkbox')) await user.click(box)
    await user.click(screen.getByRole('button', { name: 'Compare the two selected tests' }))
    expect(await screen.findByText('Your plan does not include history that far back.')).toBeInTheDocument()
  })

  it('has no accessibility violations', async () => {
    const { container } = renderAt('/app/history')
    await screen.findByText('Conversation: job interview')
    expect(await a11yViolations(container)).toEqual([])
  })
})
