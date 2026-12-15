import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { makeUser, renderAt } from '../../test/helpers'
import { OnboardingPage } from './OnboardingPage'

const completeOnboarding = vi.fn()
const reloadUser = vi.fn()
let currentUser = makeUser()
vi.mock('../../services/usersApi', () => ({ completeOnboarding: (...a: unknown[]) => completeOnboarding(...a) }))
vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ user: currentUser, reloadUser }) }))
vi.mock('../../context/ToastContext', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }) }))

function renderWizard() {
  return renderAt(
    '/app/onboarding',
    <>
      <Route path="/app/onboarding" element={<OnboardingPage />} />
      <Route path="/app" element={<div>dashboard</div>} />
    </>,
  )
}

async function step1(user: ReturnType<typeof userEvent.setup>) {
  await user.selectOptions(screen.getByLabelText('What is your first language?'), 'Bengali')
  await user.click(screen.getByLabelText(/B1 Intermediate/))
  await user.click(screen.getByRole('button', { name: 'Next' }))
}

describe('OnboardingPage', () => {
  beforeEach(() => {
    completeOnboarding.mockReset()
    reloadUser.mockReset()
    currentUser = makeUser()
  })

  it('will not leave the first step until language and level are chosen', async () => {
    const user = userEvent.setup()
    renderWizard()
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(screen.getByText('Choose your first language.')).toBeInTheDocument()
    expect(screen.getByText(/Choose the level that fits you best/)).toBeInTheDocument()
    expect(screen.getByText('Step 1 of 4')).toBeInTheDocument()
  })

  it('shows module, band and date only for learners planning IELTS', async () => {
    const user = userEvent.setup()
    renderWizard()
    await step1(user)
    expect(screen.queryByLabelText('Target band score')).not.toBeInTheDocument()
    await user.click(screen.getByLabelText('I am preparing, with no date yet'))
    expect(screen.getByLabelText('Target band score')).toBeInTheDocument()
    expect(screen.getByLabelText('Academic')).toBeInTheDocument()
    await user.click(screen.getByLabelText('I am not planning to take IELTS'))
    expect(screen.queryByLabelText('Target band score')).not.toBeInTheDocument()
  })

  it('asks for the missing IELTS details before continuing', async () => {
    const user = userEvent.setup()
    renderWizard()
    await step1(user)
    await user.click(screen.getByLabelText('I have booked my test'))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(screen.getByText('Choose Academic or General Training.')).toBeInTheDocument()
    expect(screen.getByText('Choose your target band score.')).toBeInTheDocument()
  })

  it('saves everything in one request and goes to the dashboard', async () => {
    completeOnboarding.mockResolvedValue(undefined)
    reloadUser.mockResolvedValue(undefined)
    const user = userEvent.setup()
    renderWizard()
    await step1(user)
    await user.click(screen.getByLabelText('I am preparing, with no date yet'))
    await user.click(screen.getByLabelText('Academic'))
    await user.selectOptions(screen.getByLabelText('Target band score'), '7.0')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await user.click(screen.getByLabelText('Prepare for IELTS Speaking'))
    await user.click(screen.getByLabelText('Improve fluency'))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await user.click(screen.getByLabelText('30 minutes'))
    await user.click(screen.getByRole('button', { name: 'Finish' }))

    await waitFor(() => expect(screen.getByText('dashboard')).toBeInTheDocument())
    expect(completeOnboarding).toHaveBeenCalledTimes(1)
    const body = completeOnboarding.mock.calls[0]?.[0] as Record<string, unknown>
    expect(body).toMatchObject({
      native_language: 'Bengali', current_level: 'B1', ielts_status: 'preparing', ielts_module: 'academic',
      target_band: '7.0', daily_minutes: 30, goals: ['ielts_speaking', 'fluency'], exam_date: null,
    })
    expect(reloadUser).toHaveBeenCalled()
  })

  it('goes back without losing answers', async () => {
    const user = userEvent.setup()
    renderWizard()
    await step1(user)
    await user.click(screen.getByRole('button', { name: 'Back' }))
    expect(screen.getByLabelText('What is your first language?')).toHaveValue('Bengali')
    expect(screen.getByLabelText(/B1 Intermediate/)).toBeChecked()
  })

  it('keeps the form and shows the error when saving fails', async () => {
    completeOnboarding.mockRejectedValue(new Error('Network Error'))
    const user = userEvent.setup()
    renderWizard()
    await step1(user)
    await user.click(screen.getByLabelText('I am not planning to take IELTS'))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await user.click(screen.getByLabelText('Improve grammar'))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await user.click(screen.getByLabelText('10 minutes'))
    await user.click(screen.getByRole('button', { name: 'Finish' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('could not reach the server')
    expect(screen.getByLabelText('10 minutes')).toBeChecked()
  })

  it('pre-fills from the saved plan when editing', async () => {
    currentUser = makeUser({
      onboarding_completed: true,
      goals: ['grammar'],
      profile: { ...makeUser().profile, native_language: 'Hindi', current_level: 'C1' },
    })
    renderWizard()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Edit your learning plan')
    expect(screen.getByLabelText('What is your first language?')).toHaveValue('Hindi')
    expect(screen.getByLabelText(/C1 Advanced/)).toBeChecked()
  })
})
