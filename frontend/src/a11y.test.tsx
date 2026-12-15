import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

import { ConfirmDialog } from './components/ui'
import { AppHomePage } from './features/dashboard/AppHomePage'
import { ForgotPasswordPage } from './features/auth/pages/ForgotPasswordPage'
import { LoginPage } from './features/auth/pages/LoginPage'
import { RegisterPage } from './features/auth/pages/RegisterPage'
import { OnboardingPage } from './features/onboarding/OnboardingPage'
import { SettingsPage } from './features/settings/SettingsPage'
import { SubscriptionPage } from './features/subscription/SubscriptionPage'
import { AppLayout } from './layouts/AppLayout'
import { PublicLayout } from './layouts/PublicLayout'
import { ContactPage } from './pages/public/ContactPage'
import { FeaturesPage } from './pages/public/FeaturesPage'
import { HomePage } from './pages/public/HomePage'
import { IeltsPage } from './pages/public/IeltsPage'
import { LegalPage } from './pages/public/LegalPage'
import { PricingPage } from './pages/public/PricingPage'
import { a11yViolations } from './test/a11y'
import { makeUser } from './test/helpers'

const user = makeUser({ onboarding_completed: true, goals: ['ielts_speaking'] })

vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({
    user, status: 'authenticated', sessionEnded: false, clearSessionEnded: vi.fn(),
    signIn: vi.fn(), signOut: vi.fn(), reloadUser: vi.fn(),
  }),
}))
vi.mock('./context/ToastContext', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }) }))
vi.mock('./services/publicApi', () => ({
  fetchPlans: () =>
    Promise.resolve({
      payments_enabled: false,
      plans: [
        { code: 'free', name: 'Free', prices: [], entitlements: { speaking_minutes_per_day: 10, mock_tests_per_month: 1, report_detail: 'basic', grammar_vocab_analysis: 'basic', pronunciation_lab: false, analytics_level: 'basic', study_plan: false, priority_processing: false, history_days: 7, vocabulary_notebook_limit: 100, ai_text_requests_per_day: 30, max_concurrent_sessions: 1, monthly_cost_ceiling_usd: null } },
      ],
    }),
}))
vi.mock('./services/authApi', () => ({ listSessions: () => Promise.resolve([]), startGoogle: vi.fn(), resendVerification: vi.fn() }))
vi.mock('./services/usersApi', () => ({
  fetchMyPlan: () => Promise.resolve({ plan_code: 'free', plan_name: 'Free', source: 'plan', entitlements: { speaking_minutes_per_day: 10, mock_tests_per_month: 1, report_detail: 'basic', grammar_vocab_analysis: 'basic', pronunciation_lab: false, analytics_level: 'basic', study_plan: false, priority_processing: false, history_days: 7, vocabulary_notebook_limit: 100, ai_text_requests_per_day: 30, max_concurrent_sessions: 1, monthly_cost_ceiling_usd: null } }),
  fetchAllowances: () => Promise.resolve([
    { feature: 'speaking_seconds', unit: 'seconds', limit: 600, used: 480, remaining: 120, resets_at: '2099-01-01T00:00:00Z', warning: 'near_limit' },
    { feature: 'mock_tests', unit: 'count', limit: 1, used: 1, remaining: 0, resets_at: '2099-01-01T00:00:00Z', warning: 'exhausted' },
  ]),
}))

function mount(path: string, element: JSX.Element, layout?: JSX.Element) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>{layout ? <Route element={layout}><Route path={path} element={element} /></Route> : <Route path={path} element={element} />}</Routes>
    </MemoryRouter>,
  )
}

describe('automated accessibility checks (axe-core, WCAG 2.1 A and AA rules that work without a browser)', () => {
  interface ScreenCase {
    name: string
    path: string
    element: JSX.Element
    layout?: JSX.Element
  }

  const screens: ScreenCase[] = [
    { name: 'login', path: '/login', element: <LoginPage /> },
    { name: 'register', path: '/register', element: <RegisterPage /> },
    { name: 'forgot password', path: '/forgot-password', element: <ForgotPasswordPage /> },
    { name: 'onboarding', path: '/app/onboarding', element: <OnboardingPage /> },
    { name: 'dashboard', path: '/app', element: <AppHomePage />, layout: <AppLayout /> },
    { name: 'settings', path: '/app/settings', element: <SettingsPage />, layout: <AppLayout /> },
    { name: 'home', path: '/', element: <HomePage />, layout: <PublicLayout /> },
    { name: 'features', path: '/features', element: <FeaturesPage />, layout: <PublicLayout /> },
    { name: 'ielts', path: '/ielts', element: <IeltsPage />, layout: <PublicLayout /> },
    { name: 'contact', path: '/contact', element: <ContactPage />, layout: <PublicLayout /> },
    { name: 'privacy policy draft', path: '/privacy', element: <LegalPage slug="privacy" />, layout: <PublicLayout /> },
  ]

  it.each(screens)('$name has no violations', async ({ path, element, layout }) => {
    const { container } = mount(path, element, layout)
    expect(await a11yViolations(container)).toEqual([])
  })

  it('pricing has no violations once plans have loaded', async () => {
    const { container } = mount('/pricing', <PricingPage />, <PublicLayout />)
    await screen.findByRole('heading', { name: 'Free' })
    expect(await a11yViolations(container)).toEqual([])
  })

  it('subscription, with allowance bars in warning and full states, has no violations', async () => {
    const { container } = mount('/app/subscription', <SubscriptionPage />, <AppLayout />)
    await screen.findByText('AI speaking practice today')
    expect(await a11yViolations(container)).toEqual([])
  })

  it('a form with validation errors has no violations', async () => {
    const { container } = mount('/register', <RegisterPage />)
    await userEvent.setup().click(screen.getByRole('button', { name: 'Create account' }))
    expect(screen.getAllByText(/Enter|Accept|You must/).length).toBeGreaterThan(0)
    expect(await a11yViolations(container)).toEqual([])
  })

  it('every onboarding step has no violations', async () => {
    const { container } = mount('/app/onboarding', <OnboardingPage />)
    const u = userEvent.setup()
    await u.selectOptions(screen.getByLabelText('What is your first language?'), 'Bengali')
    await u.click(screen.getByLabelText(/B1 Intermediate/))
    expect(await a11yViolations(container)).toEqual([])
    await u.click(screen.getByRole('button', { name: 'Next' }))
    await u.click(screen.getByLabelText('I am preparing, with no date yet'))
    expect(await a11yViolations(container)).toEqual([])
    await u.click(screen.getByLabelText('Academic'))
    await u.selectOptions(screen.getByLabelText('Target band score'), '7.0')
    await u.click(screen.getByRole('button', { name: 'Next' }))
    expect(await a11yViolations(container)).toEqual([])
    await u.click(screen.getByLabelText('Improve fluency'))
    await u.click(screen.getByRole('button', { name: 'Next' }))
    expect(await a11yViolations(container)).toEqual([])
  })

  it('the confirm dialog has no violations', async () => {
    const { baseElement } = render(
      <ConfirmDialog open title="Delete your account?" confirmLabel="Delete" danger onConfirm={vi.fn()} onCancel={vi.fn()}>
        <p>This cannot be undone.</p>
      </ConfirmDialog>,
    )
    expect(await a11yViolations(baseElement)).toEqual([])
  })

  it('the detector can fail: it reports an unlabelled input', async () => {
    const { container } = render(<input type="text" />)
    expect((await a11yViolations(container)).length).toBeGreaterThan(0)
  })
})
