import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { normalizeApiError } from '../../../utils/errors'
import { apiFailure, renderAt } from '../../../test/helpers'
import { RegisterPage } from './RegisterPage'

const register = vi.fn()
const startGoogle = vi.fn()
vi.mock('../../../services/authApi', () => ({
  register: (...args: unknown[]) => register(...args),
  startGoogle: (...args: unknown[]) => startGoogle(...args),
}))

const PASSWORD = 'correct horse battery staple'

function renderRegister() {
  return renderAt('/register', <Route path="/register" element={<RegisterPage />} />)
}

async function fillValid(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('Full name'), 'Ada Lovelace')
  await user.type(screen.getByLabelText('Email'), 'ada@example.com')
  await user.type(screen.getByLabelText('Password'), PASSWORD)
  await user.type(screen.getByLabelText('Confirm password'), PASSWORD)
  await user.click(screen.getByLabelText(/I accept the/))
  await user.click(screen.getByLabelText('I am 16 years old or older.'))
}

describe('RegisterPage', () => {
  beforeEach(() => {
    register.mockReset()
    startGoogle.mockReset()
  })

  it('reports every invalid field and does not call the API', async () => {
    const user = userEvent.setup()
    renderRegister()
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(register).not.toHaveBeenCalled()
    expect(screen.getByText('Enter your name.')).toBeInTheDocument()
    expect(screen.getByText('Enter your email address.')).toBeInTheDocument()
    expect(screen.getByText('Choose a password.')).toBeInTheDocument()
    expect(screen.getByText(/You must be 16 or older/)).toBeInTheDocument()
    expect(screen.getByLabelText('Full name')).toHaveFocus()
  })

  it('refuses a mismatched password confirmation', async () => {
    const user = userEvent.setup()
    renderRegister()
    await fillValid(user)
    await user.clear(screen.getByLabelText('Confirm password'))
    await user.type(screen.getByLabelText('Confirm password'), 'something else entirely')
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(screen.getByText('The passwords do not match.')).toBeInTheDocument()
    expect(register).not.toHaveBeenCalled()
  })

  it('submits the consents and shows a neutral confirmation', async () => {
    register.mockResolvedValue({ message: 'ok' })
    const user = userEvent.setup()
    renderRegister()
    await fillValid(user)
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(register).toHaveBeenCalledWith({
      email: 'ada@example.com',
      password: PASSWORD,
      full_name: 'Ada Lovelace',
      accept_terms: true,
      confirm_age: true,
    })
    // The wording must not reveal whether the address was already registered.
    expect(await screen.findByText(/If this address can be registered/)).toBeInTheDocument()
  })

  it('shows the server password feedback on the password field', async () => {
    register.mockRejectedValue(
      normalizeApiError(apiFailure(422, 'weak_password', 'Choose a stronger password.', { problems: ['This password is too easy to guess.'] })),
    )
    const user = userEvent.setup()
    renderRegister()
    await fillValid(user)
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('This password is too easy to guess.')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toHaveAttribute('aria-invalid', 'true')
  })

  it('keeps the form filled in when the network fails', async () => {
    register.mockRejectedValue(new Error('Network Error'))
    const user = userEvent.setup()
    renderRegister()
    await fillValid(user)
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('could not reach the server')
    expect(screen.getByLabelText('Email')).toHaveValue('ada@example.com')
  })

  it('will not start Google sign-up until both consents are ticked', async () => {
    const user = userEvent.setup()
    renderRegister()
    await user.click(screen.getByRole('button', { name: 'Sign up with Google' }))
    expect(startGoogle).not.toHaveBeenCalled()
    expect(screen.getByText(/Accept the Terms/)).toBeInTheDocument()
  })
})
