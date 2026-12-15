import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { normalizeApiError } from '../../../utils/errors'
import { apiFailure, renderAt } from '../../../test/helpers'
import { LoginPage } from './LoginPage'

const signIn = vi.fn()
const auth = { signIn, sessionEnded: false, clearSessionEnded: vi.fn() }

vi.mock('../../../context/AuthContext', () => ({ useAuth: () => auth }))
vi.mock('../../../services/authApi', () => ({ startGoogle: vi.fn() }))

function renderLogin(path = '/login') {
  return renderAt(
    path,
    <>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/app" element={<div>app home</div>} />
      <Route path="/app/ielts" element={<div>ielts page</div>} />
      <Route path="/forgot-password" element={<div>forgot</div>} />
    </>,
  )
}

describe('LoginPage', () => {
  beforeEach(() => {
    signIn.mockReset()
    auth.sessionEnded = false
  })

  it('validates before calling the API and focuses the first problem', async () => {
    const user = userEvent.setup()
    renderLogin()
    await user.click(screen.getByRole('button', { name: 'Log in' }))
    expect(signIn).not.toHaveBeenCalled()
    expect(screen.getByText('Enter your email address.')).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveFocus()
    expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true')
  })

  it('signs in with a trimmed email and goes to the app', async () => {
    signIn.mockResolvedValue(undefined)
    const user = userEvent.setup()
    renderLogin()
    await user.type(screen.getByLabelText('Email'), '  ada@example.com ')
    await user.type(screen.getByLabelText('Password'), 'correct horse battery staple')
    await user.click(screen.getByRole('button', { name: 'Log in' }))
    await waitFor(() => expect(screen.getByText('app home')).toBeInTheDocument())
    expect(signIn).toHaveBeenCalledWith('ada@example.com', 'correct horse battery staple')
  })

  it('returns to the page the user was trying to reach', async () => {
    signIn.mockResolvedValue(undefined)
    const user = userEvent.setup()
    renderLogin('/login?next=%2Fapp%2Fielts')
    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'pw')
    await user.click(screen.getByRole('button', { name: 'Log in' }))
    await waitFor(() => expect(screen.getByText('ielts page')).toBeInTheDocument())
  })

  it('ignores a hostile next parameter', async () => {
    signIn.mockResolvedValue(undefined)
    const user = userEvent.setup()
    renderLogin('/login?next=https%3A%2F%2Fevil.example')
    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'pw')
    await user.click(screen.getByRole('button', { name: 'Log in' }))
    await waitFor(() => expect(screen.getByText('app home')).toBeInTheDocument())
  })

  it('shows a generic message for wrong credentials and stays on the page', async () => {
    signIn.mockRejectedValue(normalizeApiError(apiFailure(401, 'invalid_credentials')))
    const user = userEvent.setup()
    renderLogin()
    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'wrong')
    await user.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password.')
    expect(screen.getByLabelText('Password')).toHaveValue('wrong')
  })

  it('tells the user when they are rate limited', async () => {
    signIn.mockRejectedValue(
      normalizeApiError({ response: { status: 429, data: { error: { code: 'rate_limited', message: 'x' } }, headers: { 'retry-after': '600' } } }),
    )
    const user = userEvent.setup()
    renderLogin()
    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'pw')
    await user.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('10 minutes')
  })

  it('shows a friendly message when the server cannot be reached', async () => {
    signIn.mockRejectedValue(new Error('Network Error'))
    const user = userEvent.setup()
    renderLogin()
    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'pw')
    await user.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('could not reach the server')
  })

  it('explains that the session ended after an expiry', () => {
    auth.sessionEnded = true
    renderLogin()
    expect(screen.getByRole('status')).toHaveTextContent('session has ended')
  })

  it('disables the form while the request is in flight', async () => {
    let finish!: () => void
    signIn.mockReturnValue(new Promise<void>((resolve) => (finish = resolve)))
    const user = userEvent.setup()
    renderLogin()
    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'pw')
    await user.click(screen.getByRole('button', { name: 'Log in' }))
    expect(screen.getByRole('button', { name: /Log in/ })).toBeDisabled()
    expect(screen.getByLabelText('Email')).toBeDisabled()
    finish()
    await waitFor(() => expect(screen.getByText('app home')).toBeInTheDocument())
  })
})
