import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { normalizeApiError } from '../../utils/errors'
import { apiFailure, renderAt } from '../../test/helpers'
import { ContactPage } from './ContactPage'

const sendContact = vi.fn()
vi.mock('../../services/publicApi', () => ({ sendContact: (...a: unknown[]) => sendContact(...a) }))

const renderPage = () => renderAt('/contact', <Route path="/contact" element={<ContactPage />} />)

async function fill(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('Your name'), 'Ada')
  await user.type(screen.getByLabelText('Email'), 'ada@example.com')
  await user.type(screen.getByLabelText('Message'), 'I have a question about plans.')
}

describe('ContactPage', () => {
  beforeEach(() => {
    sendContact.mockReset()
  })

  it('validates before sending', async () => {
    const user = userEvent.setup()
    renderPage()
    await user.click(screen.getByRole('button', { name: 'Send message' }))
    expect(sendContact).not.toHaveBeenCalled()
    expect(screen.getByText('Enter your name.')).toBeInTheDocument()
    expect(screen.getByText(/Write at least 10 characters/)).toBeInTheDocument()
    expect(screen.getByLabelText('Your name')).toHaveFocus()
  })

  it('sends the message with an empty honeypot and confirms', async () => {
    sendContact.mockResolvedValue({ message: 'ok' })
    const user = userEvent.setup()
    renderPage()
    await fill(user)
    await user.click(screen.getByRole('button', { name: 'Send message' }))
    expect(sendContact).toHaveBeenCalledWith({ name: 'Ada', email: 'ada@example.com', message: 'I have a question about plans.', website: '' })
    expect(await screen.findByText(/Your message has been sent/)).toBeInTheDocument()
  })

  it('explains when the form is switched off', async () => {
    sendContact.mockRejectedValue(normalizeApiError(apiFailure(503, 'contact_unavailable')))
    const user = userEvent.setup()
    renderPage()
    await fill(user)
    await user.click(screen.getByRole('button', { name: 'Send message' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('not available right now')
    expect(screen.getByLabelText('Message')).toHaveValue('I have a question about plans.')
  })

  it('shows a character counter', async () => {
    const user = userEvent.setup()
    renderPage()
    await user.type(screen.getByLabelText('Message'), 'hello')
    expect(screen.getByText('5 of 2000 characters')).toBeInTheDocument()
  })
})
