import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { a11yViolations } from '../../test/a11y'
import { renderAt } from '../../test/helpers'
import type { Allowance, Entitlements, Plan, PlanPrice } from '../../types/api'
import type { CurrentSubscription, ManualOrder, PaymentRow, SubscriptionInfo } from '../../types/billing'
import { SubscriptionPage } from './SubscriptionPage'

const fetchMyPlan = vi.fn()
const fetchAllowances = vi.fn()
const fetchPlans = vi.fn()
const billing = vi.hoisted(() => ({
  fetchCurrentSubscription: vi.fn(),
  fetchPayments: vi.fn(),
  startCheckout: vi.fn(),
  openBillingPortal: vi.fn(),
  cancelSubscription: vi.fn(),
  createManualOrder: vi.fn(),
  submitManualOrder: vi.fn(),
  withdrawManualOrder: vi.fn(),
}))
const nav = vi.hoisted(() => ({ goToPaymentPage: vi.fn() }))
vi.mock('../../services/usersApi', () => ({ fetchMyPlan: () => fetchMyPlan(), fetchAllowances: () => fetchAllowances() }))
vi.mock('../../services/publicApi', () => ({ fetchPlans: () => fetchPlans() }))
vi.mock('../../services/billingApi', () => billing)
vi.mock('../../utils/navigation', async (original) => ({ ...(await original<typeof import('../../utils/navigation')>()), goToPaymentPage: nav.goToPaymentPage }))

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

// Prices in these tests are made-up numbers.
const card: PlanPrice = { provider: 'stripe', kind: 'recurring', interval: 'month', duration_days: null, currency: 'USD', amount_minor: 1000 }
const pass: PlanPrice = { provider: 'manual', kind: 'prepaid_pass', interval: null, duration_days: 30, currency: 'BDT', amount_minor: 50000 }
const plans: Plan[] = [
  { code: 'free', name: 'Free', entitlements: e, prices: [] },
  { code: 'pro', name: 'Pro', entitlements: e, prices: [card, pass] },
]

const none: CurrentSubscription = {
  payments_enabled: true,
  card_payments_available: true,
  manual_payments_available: true,
  subscription: null,
  open_manual_order: null,
  manual_payment_instructions: 'Send the money to the account on the pricing page.\nThen enter the transaction ID.',
}
const sub = (over: Partial<SubscriptionInfo> = {}): SubscriptionInfo => ({
  status: 'active', provider: 'stripe', kind: 'recurring', plan_code: 'pro', plan_name: 'Pro',
  current_period_end: '2099-03-05T12:00:00Z', cancel_at_period_end: false, grace_until: null, grants_access: true, ...over,
})
const order = (over: Partial<ManualOrder> = {}): ManualOrder => ({
  id: 'order-1', status: 'pending', plan_code: 'pro', plan_name: 'Pro', duration_days: 30, amount_minor: 50000, currency: 'BDT',
  reference: 'SM-ABCD2345', transaction_id: null, created_at: '2026-12-18T10:00:00Z', ...over,
})
const payment = (over: Partial<PaymentRow> = {}): PaymentRow => ({
  id: 'p1', provider: 'stripe', status: 'succeeded', amount_minor: 1000, currency: 'USD', plan_code: 'pro', created_at: '2026-12-01T12:00:00Z',
  paid_at: '2026-12-01T12:00:00Z', invoice_url: 'https://invoice.stripe.com/i/1', reference: null, transaction_id: null, failure_reason: null,
  review_note: null, ...over,
})

const renderPage = (search = '') =>
  renderAt(`/app/subscription${search}`, <Route path="/app/subscription" element={<SubscriptionPage />} />)

function freePlan() {
  fetchMyPlan.mockResolvedValue({ plan_code: 'free', plan_name: 'Free', entitlements: e, source: 'plan' })
}

describe('SubscriptionPage', () => {
  beforeEach(() => {
    fetchMyPlan.mockReset()
    freePlan()
    fetchPlans.mockReset().mockResolvedValue({ payments_enabled: false, plans })
    fetchAllowances.mockReset().mockResolvedValue(allowances)
    for (const fn of Object.values(billing)) fn.mockReset()
    nav.goToPaymentPage.mockReset().mockReturnValue(true)
    billing.fetchCurrentSubscription.mockResolvedValue({ ...none, payments_enabled: false, card_payments_available: false, manual_payments_available: false })
    billing.fetchPayments.mockResolvedValue([])
  })

  it('shows the plan and what is left of each allowance', async () => {
    renderPage()
    expect(await screen.findByText('AI speaking practice today')).toBeInTheDocument()
    expect(screen.getByText('2 minutes left')).toBeInTheDocument()
    expect(screen.getByText('8 of 10 minutes used.', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('None left')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'IELTS mock tests this month' })).toHaveAttribute('aria-valuenow', '100')
  })

  it('tells the learner there is nothing to buy yet, and offers no buttons', async () => {
    renderPage()
    expect(await screen.findByText(/Paid plans are not open yet/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Subscribe/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Order/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Payment history' })).not.toBeInTheDocument()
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

  describe('when payments are open', () => {
    beforeEach(() => {
      fetchPlans.mockResolvedValue({ payments_enabled: true, plans })
      billing.fetchCurrentSubscription.mockResolvedValue(none)
    })

    it('offers a card subscription and a prepaid pass, with the price in the button name', async () => {
      renderPage()
      expect(await screen.findByRole('button', { name: 'Subscribe to Pro, $10.00 per month' })).toBeEnabled()
      expect(screen.getByRole('button', { name: /^Order Pro, .*30 days$/ })).toBeEnabled()
    })

    it('sends the learner to the payment page, and changes nothing here', async () => {
      billing.startCheckout.mockResolvedValue('https://checkout.stripe.com/c/pay/cs_1')
      const user = userEvent.setup()
      renderPage()
      await user.click(await screen.findByRole('button', { name: 'Subscribe to Pro, $10.00 per month' }))
      expect(billing.startCheckout).toHaveBeenCalledWith('pro', 'month')
      expect(nav.goToPaymentPage).toHaveBeenCalledWith('https://checkout.stripe.com/c/pay/cs_1')
      expect(fetchMyPlan).toHaveBeenCalledTimes(1) // the plan is not re-read as if something had been bought
    })

    it('shows the server message when checkout cannot start', async () => {
      billing.startCheckout.mockRejectedValue({
        response: { status: 502, data: { error: { code: 'payment_provider_error', message: 'We could not start the payment.', details: {} } } },
      })
      const user = userEvent.setup()
      renderPage()
      await user.click(await screen.findByRole('button', { name: 'Subscribe to Pro, $10.00 per month' }))
      expect(await screen.findByRole('alert')).toHaveTextContent('We could not start the payment.')
      expect(nav.goToPaymentPage).not.toHaveBeenCalled()
    })

    it('says so when a reply does not lead to a safe page', async () => {
      billing.startCheckout.mockResolvedValue('http://insecure.test')
      nav.goToPaymentPage.mockReturnValue(false)
      const user = userEvent.setup()
      renderPage()
      await user.click(await screen.findByRole('button', { name: 'Subscribe to Pro, $10.00 per month' }))
      expect(await screen.findByRole('alert')).toHaveTextContent('could not open the payment page')
    })

    it('hides card options that are not set up, and says when nothing can be bought', async () => {
      billing.fetchCurrentSubscription.mockResolvedValue({ ...none, card_payments_available: false, manual_payments_available: false })
      renderPage()
      expect(await screen.findByText(/no way to pay is ready yet/)).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /Subscribe/ })).not.toBeInTheDocument()
    })

    it('orders a pass, then shows the order with its reference and the owner\'s instructions', async () => {
      billing.createManualOrder.mockResolvedValue(order())
      billing.fetchCurrentSubscription.mockResolvedValueOnce(none).mockResolvedValue({ ...none, open_manual_order: order() })
      const user = userEvent.setup()
      renderPage()
      await user.click(await screen.findByRole('button', { name: /^Order Pro/ }))
      expect(billing.createManualOrder).toHaveBeenCalledWith('pro', 30)
      expect(await screen.findByText('SM-ABCD2345')).toBeInTheDocument()
      expect(screen.getByText(/Send the money to the account/)).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /^Order Pro/ })).not.toBeInTheDocument() // one order at a time
    })

    describe('with an open order', () => {
      beforeEach(() => billing.fetchCurrentSubscription.mockResolvedValue({ ...none, open_manual_order: order() }))

      it('checks the transaction id before sending it', async () => {
        const user = userEvent.setup()
        renderPage()
        await user.type(await screen.findByLabelText('Transaction ID from your payment receipt'), 'ab')
        await user.click(screen.getByRole('button', { name: 'Send for review' }))
        expect(await screen.findByText(/Enter the transaction ID/)).toBeInTheDocument()
        expect(billing.submitManualOrder).not.toHaveBeenCalled()
      })

      it('sends a clean, upper-case id and then waits for a person to approve it', async () => {
        billing.submitManualOrder.mockResolvedValue(order({ status: 'pending_review', transaction_id: '8N7A6D5EE7M' }))
        billing.fetchCurrentSubscription
          .mockResolvedValueOnce({ ...none, open_manual_order: order() })
          .mockResolvedValue({ ...none, open_manual_order: order({ status: 'pending_review', transaction_id: '8N7A6D5EE7M' }) })
        const user = userEvent.setup()
        renderPage()
        await user.type(await screen.findByLabelText('Transaction ID from your payment receipt'), '  8n7a6d5ee7m ')
        await user.click(screen.getByRole('button', { name: 'Send for review' }))
        expect(billing.submitManualOrder).toHaveBeenCalledWith('order-1', '8N7A6D5EE7M')
        expect(await screen.findByText(/A person checks each payment/)).toBeInTheDocument()
        expect(screen.queryByLabelText('Transaction ID from your payment receipt')).not.toBeInTheDocument()
      })

      it('shows the server message when the id was already used', async () => {
        billing.submitManualOrder.mockRejectedValue({
          response: { status: 409, data: { error: { code: 'transaction_already_used', message: 'That transaction ID has already been used.', details: {} } } },
        })
        const user = userEvent.setup()
        renderPage()
        await user.type(await screen.findByLabelText('Transaction ID from your payment receipt'), 'ABCD1234')
        await user.click(screen.getByRole('button', { name: 'Send for review' }))
        expect(await screen.findByRole('alert')).toHaveTextContent('already been used')
      })

      it('lets the learner withdraw an order that has not been sent', async () => {
        billing.withdrawManualOrder.mockResolvedValue({ message: 'ok' })
        billing.fetchCurrentSubscription.mockResolvedValueOnce({ ...none, open_manual_order: order() }).mockResolvedValue(none)
        const user = userEvent.setup()
        renderPage()
        await user.click(await screen.findByRole('button', { name: 'Withdraw this order' }))
        expect(billing.withdrawManualOrder).toHaveBeenCalledWith('order-1')
        expect(await screen.findByRole('button', { name: /^Order Pro/ })).toBeInTheDocument()
      })
    })

    describe('with a card subscription', () => {
      beforeEach(() => {
        fetchMyPlan.mockResolvedValue({ plan_code: 'pro', plan_name: 'Pro', entitlements: e, source: 'plan' })
        billing.fetchCurrentSubscription.mockResolvedValue({ ...none, subscription: sub() })
      })

      it('says when it renews, and does not offer to buy again or to buy a pass', async () => {
        renderPage()
        expect(await screen.findByText(/^Renews on/)).toBeInTheDocument()
        expect(screen.getByRole('button', { name: 'Subscribe to Pro, $10.00 per month' })).toBeDisabled()
        expect(screen.queryByRole('button', { name: /^Order Pro/ })).not.toBeInTheDocument()
      })

      it('opens the billing page of the payment provider', async () => {
        billing.openBillingPortal.mockResolvedValue('https://billing.stripe.com/p/session/s_1')
        const user = userEvent.setup()
        renderPage()
        await user.click(await screen.findByRole('button', { name: 'Update card or view invoices' }))
        expect(nav.goToPaymentPage).toHaveBeenCalledWith('https://billing.stripe.com/p/session/s_1')
      })

      it('asks before canceling, explains what happens, and cancels only after the learner confirms', async () => {
        billing.cancelSubscription.mockResolvedValue({ message: 'ok' })
        billing.fetchCurrentSubscription
          .mockResolvedValueOnce({ ...none, subscription: sub() })
          .mockResolvedValue({ ...none, subscription: sub({ cancel_at_period_end: true }) })
        const user = userEvent.setup()
        renderPage()
        await user.click(await screen.findByRole('button', { name: 'Cancel subscription' }))
        const dialog = await screen.findByRole('dialog')
        expect(within(dialog).getByText(/You keep your plan until the end of the period/)).toBeInTheDocument()
        expect(billing.cancelSubscription).not.toHaveBeenCalled()
        await user.click(within(dialog).getByRole('button', { name: 'Yes, cancel at the end of the period' }))
        expect(billing.cancelSubscription).toHaveBeenCalledTimes(1)
        expect(await screen.findByText(/You will not be charged again/)).toBeInTheDocument()
        expect(screen.queryByRole('button', { name: 'Cancel subscription' })).not.toBeInTheDocument()
      })

      it('keeps the subscription when the learner backs out', async () => {
        const user = userEvent.setup()
        renderPage()
        await user.click(await screen.findByRole('button', { name: 'Cancel subscription' }))
        await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Keep my subscription' }))
        expect(billing.cancelSubscription).not.toHaveBeenCalled()
      })

      it('warns when a payment failed and says how long the plan stays on', async () => {
        billing.fetchCurrentSubscription.mockResolvedValue({
          ...none,
          subscription: sub({ status: 'past_due', grace_until: '2099-03-01T12:00:00Z' }),
        })
        renderPage()
        expect(await screen.findByText(/did not go through. Your plan stays on until/)).toBeInTheDocument()
      })
    })

    describe('with a prepaid pass', () => {
      it('shows the end date, offers only the same plan to add days, and has nothing to cancel', async () => {
        const proPass = sub({ provider: 'manual', kind: 'prepaid_pass' })
        billing.fetchCurrentSubscription.mockResolvedValue({ ...none, subscription: proPass })
        fetchPlans.mockResolvedValue({
          payments_enabled: true,
          plans: [...plans, { code: 'premium', name: 'Premium', entitlements: e, prices: [{ ...pass, amount_minor: 90000 }] }],
        })
        renderPage()
        expect(await screen.findByText(/Your pass ends on/)).toBeInTheDocument()
        expect(screen.getByRole('button', { name: /^Order Pro/ })).toBeEnabled()
        expect(screen.queryByRole('button', { name: /^Order Premium/ })).not.toBeInTheDocument()
        expect(screen.queryByRole('button', { name: 'Cancel subscription' })).not.toBeInTheDocument()
      })
    })

    describe('payment history', () => {
      it('lists payments with plain status words, reasons, and receipts only for https links', async () => {
        billing.fetchPayments.mockResolvedValue([
          payment(),
          payment({ id: 'p2', status: 'failed', invoice_url: null, paid_at: null, failure_reason: 'The payment was declined.' }),
          payment({ id: 'p3', provider: 'manual', status: 'rejected', invoice_url: null, paid_at: null, reference: 'SM-REJ00001', review_note: 'No payment found for this ID.', currency: 'BDT', amount_minor: 50000 }),
          payment({ id: 'p4', invoice_url: 'javascript:alert(1)' }),
        ])
        renderPage()
        const table = await screen.findByRole('table', { name: 'Your payments, newest first' })
        expect(within(table).getAllByText('Paid', { selector: 'td' })).toHaveLength(2)
        expect(within(table).getByText('The payment was declined.')).toBeInTheDocument()
        expect(within(table).getByText('Not accepted')).toBeInTheDocument()
        expect(within(table).getByText('No payment found for this ID.')).toBeInTheDocument()
        expect(within(table).getByText('Ref SM-REJ00001')).toBeInTheDocument()
        expect(within(table).getAllByRole('link', { name: /View receipt/ })).toHaveLength(1)
        expect(within(table).getAllByText('Not available')).toHaveLength(3) // no link, and an unsafe link is not shown
      })

      it('says there are no payments yet', async () => {
        renderPage()
        expect(await screen.findByText('No payments yet.')).toBeInTheDocument()
      })
    })

    it('has no accessibility violations with a subscription, an order and a history', async () => {
      fetchMyPlan.mockResolvedValue({ plan_code: 'pro', plan_name: 'Pro', entitlements: e, source: 'plan' })
      billing.fetchCurrentSubscription.mockResolvedValue({ ...none, subscription: sub({ status: 'past_due', grace_until: '2099-03-01T12:00:00Z' }) })
      billing.fetchPayments.mockResolvedValue([payment(), payment({ id: 'p2', status: 'failed', invoice_url: null })])
      const { container } = renderPage()
      await screen.findByRole('table')
      expect(await a11yViolations(container)).toEqual([])
    })

    it('has no accessibility violations while an order is open', async () => {
      billing.fetchCurrentSubscription.mockResolvedValue({ ...none, open_manual_order: order() })
      const { container } = renderPage()
      await screen.findByLabelText('Transaction ID from your payment receipt')
      expect(await a11yViolations(container)).toEqual([])
    })
  })

  describe('coming back from the payment page', () => {
    beforeEach(() => {
      fetchPlans.mockResolvedValue({ payments_enabled: true, plans })
      billing.fetchCurrentSubscription.mockResolvedValue(none)
    })

    it('does not claim success until the server says the plan changed, and can check again', async () => {
      const user = userEvent.setup()
      renderPage('?checkout=success')
      expect(await screen.findByText(/waiting for the payment provider to confirm/)).toBeInTheDocument()
      expect(screen.queryByText(/Your subscription is active/)).not.toBeInTheDocument()
      fetchMyPlan.mockResolvedValue({ plan_code: 'pro', plan_name: 'Pro', entitlements: e, source: 'plan' })
      await user.click(screen.getByRole('button', { name: 'Check again' }))
      expect(await screen.findByText(/Your subscription is active/)).toBeInTheDocument()
    })

    it('says nothing was charged when checkout was canceled', async () => {
      renderPage('?checkout=canceled')
      expect(await screen.findByText(/You have not been charged/)).toBeInTheDocument()
      await waitFor(() => expect(fetchMyPlan).toHaveBeenCalled())
    })
  })
})
