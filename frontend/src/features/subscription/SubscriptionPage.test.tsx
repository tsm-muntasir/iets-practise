import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Allowance, Entitlements } from '../../types/api'
import { renderAt } from '../../test/helpers'
import { SubscriptionPage } from './SubscriptionPage'

const fetchMyPlan = vi.fn()
const fetchAllowances = vi.fn()
const fetchPlans = vi.fn()
vi.mock('../../services/usersApi', () => ({ fetchMyPlan: () => fetchMyPlan(), fetchAllowances: () => fetchAllowances() }))
vi.mock('../../services/publicApi', () => ({ fetchPlans: () => fetchPlans() }))

const e: Entitlements = {
  speaking_minutes_per_day: 10, mock_tests_per_month: 1, report_detail: 'basic', grammar_vocab_analysis: 'basic', pronunciation_lab: false,
  analytics_level: 'basic', study_plan: false, priority_processing: false, history_days: 7, vocabulary_notebook_limit: 100,
  ai_text_requests_per_day: 30, max_concurrent_sessions: 1, monthly_cost_ceiling_usd: null,
}
const allowances: Allowance[] = [
  { feature: 'speaking_seconds', unit: 'seconds', limit: 600, used: 480, remaining: 120, resets_at: '2099-01-01T00:00:00Z', warning: 'near_limit' },
  { feature: 'mock_tests', unit: 'count', limit: 1, used: 1, remaining: 0, resets_at: '2099-01-01T00:00:00Z', warning: 'exhausted' },
  { feature: 'ai_text_requests', unit: 'count', limit: 30, used: 0, remaining: 30, resets_at: '2099-01-01T00:00:00Z', warning: null },
]

const renderPage = () => renderAt('/app/subscription', <Route path="/app/subscription" element={<SubscriptionPage />} />)

describe('SubscriptionPage', () => {
  beforeEach(() => {
    fetchMyPlan.mockReset().mockResolvedValue({ plan_code: 'free', plan_name: 'Free', entitlements: e, source: 'plan' })
    fetchPlans.mockReset().mockResolvedValue({ payments_enabled: false, plans: [] })
    fetchAllowances.mockReset().mockResolvedValue(allowances)
  })

  it('shows the plan and what is left of each allowance', async () => {
    renderPage()
    expect(await screen.findByText('AI speaking practice today')).toBeInTheDocument()
    expect(screen.getByText('2 minutes left')).toBeInTheDocument()
    expect(screen.getByText('8 of 10 minutes used.', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('None left')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'IELTS mock tests this month' })).toHaveAttribute('aria-valuenow', '100')
  })

  it('tells the learner there is nothing to buy yet', async () => {
    renderPage()
    expect(await screen.findByText(/Paid plans are not open yet/)).toBeInTheDocument()
  })

  it('keeps the rest of the page working if allowances fail, and offers a retry', async () => {
    fetchAllowances.mockRejectedValueOnce(new Error('Network Error')).mockResolvedValueOnce(allowances)
    const user = userEvent.setup()
    renderPage()
    expect(await screen.findByText('Free')).toBeInTheDocument()
    expect(await screen.findByRole('alert')).toHaveTextContent('could not reach the server')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('AI speaking practice today')).toBeInTheDocument()
  })
})
