import { screen } from '@testing-library/react'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { makeUser, renderAt } from '../../test/helpers'
import { AppHomePage } from './AppHomePage'

let currentUser = makeUser()
vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ user: currentUser }) }))

const renderPage = () => renderAt('/app', <Route path="/app" element={<AppHomePage />} />)

describe('AppHomePage', () => {
  beforeEach(() => {
    currentUser = makeUser({
      onboarding_completed: true,
      goals: ['ielts_speaking', 'grammar'],
      profile: { ...makeUser().profile, full_name: 'Ada Lovelace', current_level: 'B1', ielts_status: 'preparing', ielts_module: 'academic', target_band: '7.0', daily_minutes: 30 },
    })
  })

  it('shows the real profile facts', () => {
    renderPage()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/Ada/)
    expect(screen.getByText('B1 Intermediate')).toBeInTheDocument()
    expect(screen.getByText('7.0')).toBeInTheDocument()
    expect(screen.getByText('30 minutes a day')).toBeInTheDocument()
  })

  it('never shows a made-up band, report or weakness', () => {
    renderPage()
    expect(screen.getByText('No estimate yet')).toBeInTheDocument()
    expect(screen.getByText('No reports yet')).toBeInTheDocument()
    expect(screen.getByText('Not enough practice to analyse')).toBeInTheDocument()
    expect(screen.getByText(/0 minutes practised/)).toBeInTheDocument()
  })

  it('does not offer practice that does not exist yet', () => {
    renderPage()
    expect(screen.getByRole('button', { name: 'Start IELTS mock test' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Continue practising' })).toBeDisabled()
  })

  it('suggests next steps from the chosen goals only', () => {
    renderPage()
    expect(screen.getByText('Take an IELTS speaking mock test')).toBeInTheDocument()
    expect(screen.getByText('Work on grammar')).toBeInTheDocument()
    expect(screen.queryByText('Build your vocabulary')).not.toBeInTheDocument()
  })

  it('warns when the email is not confirmed', () => {
    currentUser = makeUser({ email_verified: false, onboarding_completed: true })
    renderPage()
    expect(screen.getByText(/Please confirm your email address/)).toBeInTheDocument()
  })

  it('says IELTS is not planned for learners who are not preparing', () => {
    currentUser = makeUser({ onboarding_completed: true, profile: { ...makeUser().profile, ielts_status: 'not_planning' } })
    renderPage()
    expect(screen.getByText('Not planned')).toBeInTheDocument()
  })
})
