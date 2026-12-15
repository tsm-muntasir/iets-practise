import { screen } from '@testing-library/react'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { makeUser, renderAt } from '../test/helpers'
import { RequireOnboarded } from './routeGuards'

let currentUser = makeUser()
vi.mock('../context/AuthContext', () => ({ useAuth: () => ({ user: currentUser, status: 'authenticated' }) }))

const routes = (
  <Route element={<RequireOnboarded />}>
    <Route path="/app" element={<div>dashboard</div>} />
    <Route path="/app/settings" element={<div>settings</div>} />
    <Route path="/app/ielts" element={<div>ielts</div>} />
  </Route>
)

describe('RequireOnboarded', () => {
  beforeEach(() => {
    currentUser = makeUser()
  })

  it('sends a learner who has not finished set-up to onboarding', () => {
    currentUser = makeUser({ onboarding_completed: false })
    renderAt('/app', <>{routes}<Route path="/app/onboarding" element={<div>wizard</div>} /></>)
    expect(screen.getByText('wizard')).toBeInTheDocument()
  })

  it('still lets them reach Settings, so they can change a password or delete the account', () => {
    currentUser = makeUser({ onboarding_completed: false })
    renderAt('/app/settings', routes)
    expect(screen.getByText('settings')).toBeInTheDocument()
  })

  it('lets a set-up learner through', () => {
    currentUser = makeUser({ onboarding_completed: true })
    renderAt('/app/ielts', routes)
    expect(screen.getByText('ielts')).toBeInTheDocument()
  })
})
