import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Entitlements, PlansResponse } from '../../types/api'
import { renderAt } from '../../test/helpers'
import { PricingPage } from './PricingPage'

const fetchPlans = vi.fn()
vi.mock('../../services/publicApi', () => ({ fetchPlans: () => fetchPlans() }))

const base: Entitlements = {
  speaking_minutes_per_day: 10, mock_tests_per_month: 1, report_detail: 'basic', grammar_vocab_analysis: 'basic',
  pronunciation_lab: false, analytics_level: 'basic', study_plan: false, priority_processing: false, history_days: 7,
  vocabulary_notebook_limit: 100, ai_text_requests_per_day: 30, max_concurrent_sessions: 1, monthly_cost_ceiling_usd: null,
}
const plans = (priced: boolean): PlansResponse => ({
  payments_enabled: false,
  plans: [
    { code: 'free', name: 'Free', entitlements: base, prices: [] },
    { code: 'pro', name: 'Pro', entitlements: { ...base, speaking_minutes_per_day: 45, mock_tests_per_month: 8 }, prices: priced ? [{ provider: 'stripe', kind: 'recurring', interval: 'month', duration_days: null, currency: 'USD', amount_minor: 1234 }] : [] },
  ],
})

const renderPage = () => renderAt('/pricing', <Route path="/pricing" element={<PricingPage />} />)

describe('PricingPage', () => {
  beforeEach(() => {
    fetchPlans.mockReset()
  })

  it('shows a loading state, then the plans with the enforced limits', async () => {
    fetchPlans.mockResolvedValue(plans(false))
    renderPage()
    expect(screen.getByRole('status')).toHaveTextContent('Loading plans')
    expect(await screen.findByRole('heading', { name: 'Free' })).toBeInTheDocument()
    expect(screen.getByText('45 minutes of AI speaking practice per day')).toBeInTheDocument()
    expect(screen.getByText('8 full IELTS mock tests per month')).toBeInTheDocument()
  })

  it('does not invent a price, and says paid plans are not open', async () => {
    fetchPlans.mockResolvedValue(plans(false))
    renderPage()
    expect(await screen.findByText('Price to be announced')).toBeInTheDocument()
    expect(screen.getByText(/Paid plans are not open yet/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Not available yet' })).toBeDisabled()
    expect(screen.getByRole('link', { name: 'Get started free' })).toHaveAttribute('href', '/register')
  })

  it('shows a price only when the server provides one', async () => {
    fetchPlans.mockResolvedValue(plans(true))
    renderPage()
    expect(await screen.findByText('$12.34 per month')).toBeInTheDocument()
  })

  it('offers a retry when plans cannot be loaded', async () => {
    fetchPlans.mockRejectedValueOnce(new Error('Network Error')).mockResolvedValueOnce(plans(false))
    const user = userEvent.setup()
    renderPage()
    expect(await screen.findByRole('alert')).toHaveTextContent('could not reach the server')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'Free' })).toBeInTheDocument()
  })
})
