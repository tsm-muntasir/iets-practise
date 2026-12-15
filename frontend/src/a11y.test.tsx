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
vi.mock('./services/usersApi', () => ({}))

function mount(path: string, element: JSX.Element, layout?: JSX.Element) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>{layout ? <Route element={layout}><Route path={path} element={element} /></Route> : <Route path={path} element={element} />}</Routes>
    </MemoryRouter>,
  )
}

describe('automated accessibility checks (axe-core, WCAG 2.1 A and AA rules that work without a browser)', () => {
  const screens: ReadonlyArray<readonly [string, string, JSX.Element, JSX.Element?]> = [
    ['login', '/login', <LoginPage />],
    ['register', '/register', <RegisterPage />],
    ['forgot password', '/forgot-password', <ForgotPasswordPage />],
    ['onboarding', '/app/onboarding', <OnboardingPage />],
    ['dashboard', '/app', <AppHomePage />, <AppLayout />],
    ['settings', '/app/settings', <SettingsPage />, <AppLayout />],
    ['home', '/', <HomePage />, <PublicLayout />],
    ['features', '/features', <FeaturesPage />, <PublicLayout />],
    ['ielts', '/ielts', <IeltsPage />, <PublicLayout />],
    ['contact', '/contact', <ContactPage />, <PublicLayout />],
    ['privacy policy draft', '/privacy', <LegalPage slug="privacy" />, <PublicLayout />],
  ]

  it.each(screens)('%s has no violations', async (_name, path, element, layout) => {
    const { container } = mount(path, element, layout)
    expect(await a11yViolations(container)).toEqual([])
  })

  it('pricing has no violations once plans have loaded', async () => {
    const { container } = mount('/pricing', <PricingPage />, <PublicLayout />)
    await screen.findByRole('heading', { name: 'Free' })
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
