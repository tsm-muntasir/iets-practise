import { screen } from '@testing-library/react'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { renderAt } from '../test/helpers'
import { GuestOnly, RequireAuth } from './routeGuards'

let status: 'loading' | 'authenticated' | 'anonymous' = 'anonymous'
vi.mock('../context/AuthContext', () => ({ useAuth: () => ({ status }) }))

const routes = (
  <>
    <Route element={<RequireAuth />}>
      <Route path="/app" element={<div>private page</div>} />
      <Route path="/app/ielts" element={<div>ielts</div>} />
    </Route>
    <Route element={<GuestOnly />}>
      <Route path="/login" element={<div>login page</div>} />
    </Route>
  </>
)

describe('route guards', () => {
  beforeEach(() => {
    status = 'anonymous'
  })

  it('sends anonymous visitors to log in and remembers where they were going', () => {
    renderAt('/app/ielts?tab=history', routes)
    expect(screen.getByText('login page')).toBeInTheDocument()
    expect(screen.getByTestId('location')).toHaveTextContent('/login?next=%2Fapp%2Fielts%3Ftab%3Dhistory')
  })

  it('shows a loading state, not the page and not a redirect, while the session is being restored', () => {
    status = 'loading'
    renderAt('/app', routes)
    expect(screen.getByRole('status')).toBeInTheDocument()
    expect(screen.queryByText('private page')).not.toBeInTheDocument()
    expect(screen.getByTestId('location')).toHaveTextContent('/app')
  })

  it('lets signed-in users in', () => {
    status = 'authenticated'
    renderAt('/app', routes)
    expect(screen.getByText('private page')).toBeInTheDocument()
  })

  it('bounces signed-in users away from the login page', () => {
    status = 'authenticated'
    renderAt('/login', routes)
    expect(screen.getByText('private page')).toBeInTheDocument()
  })
})
