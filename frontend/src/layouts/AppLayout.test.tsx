import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

import { makeUser, renderAt } from '../test/helpers'
import { APP_MODULES } from '../content/navigation'
import { AppLayout } from './AppLayout'

const signOut = vi.fn().mockResolvedValue(undefined)
vi.mock('../context/AuthContext', () => ({ useAuth: () => ({ user: makeUser(), signOut }) }))

const renderLayout = (path = '/app') =>
  renderAt(
    path,
    <>
      <Route element={<AppLayout />}>
        <Route path="/app" element={<div>overview content</div>} />
        <Route path="/app/ielts" element={<div>ielts content</div>} />
      </Route>
      <Route path="/login" element={<div>login page</div>} />
    </>,
  )

describe('AppLayout', () => {
  it('lists every navigation item from the spec', () => {
    renderLayout()
    const nav = screen.getByRole('navigation', { name: 'Main' })
    for (const m of APP_MODULES) expect(within(nav).getByText(m.label)).toBeInTheDocument()
  })

  it('marks unbuilt modules as soon, and not the built ones', () => {
    renderLayout()
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(within(nav).getAllByText('Soon').length).toBe(APP_MODULES.filter((m) => m.phase !== null).length)
    expect(within(within(nav).getByText('Settings').closest('a')!).queryByText('Soon')).not.toBeInTheDocument()
  })

  it('highlights the current page', () => {
    renderLayout('/app/ielts')
    expect(screen.getByText('IELTS Mock Test').closest('a')).toHaveClass('active')
    expect(screen.getByText('Overview').closest('a')).not.toHaveClass('active')
  })

  it('opens and closes the menu on small screens and closes it with Escape', async () => {
    const user = userEvent.setup()
    renderLayout()
    const toggle = screen.getByRole('button', { name: 'Menu' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    await user.keyboard('{Escape}')
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
  })

  it('logs out and returns to the login page', async () => {
    const user = userEvent.setup()
    renderLayout()
    await user.click(screen.getByRole('button', { name: 'Log out' }))
    expect(await screen.findByText('login page')).toBeInTheDocument()
    expect(signOut).toHaveBeenCalled()
  })
})
