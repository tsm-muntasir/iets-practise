import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { normalizeApiError } from '../../utils/errors'
import { apiFailure, makeUser } from '../../test/helpers'
import { DataSection } from './DataSection'

const requestDeletion = vi.fn()
const exportMyData = vi.fn()
const downloadBlob = vi.fn()
const signOut = vi.fn()
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() }
let currentUser = makeUser()

vi.mock('../../services/usersApi', () => ({
  requestDeletion: (...a: unknown[]) => requestDeletion(...a),
  exportMyData: () => exportMyData(),
}))
vi.mock('../../utils/download', () => ({ downloadBlob: (...a: unknown[]) => downloadBlob(...a) }))
vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ user: currentUser, signOut }) }))
vi.mock('../../context/ToastContext', () => ({ useToast: () => toast }))

const renderSection = () => render(<MemoryRouter><DataSection /></MemoryRouter>)

describe('DataSection', () => {
  beforeEach(() => {
    for (const fn of [requestDeletion, exportMyData, downloadBlob, signOut, toast.success, toast.error, toast.info]) fn.mockReset()
    currentUser = makeUser()
  })

  it('downloads the export as a file', async () => {
    exportMyData.mockResolvedValue(new Blob(['{}']))
    const user = userEvent.setup()
    renderSection()
    await user.click(screen.getByRole('button', { name: 'Download my data' }))
    await waitFor(() => expect(downloadBlob).toHaveBeenCalled())
    expect(downloadBlob.mock.calls[0]?.[1]).toBe('speakmaster-data-export.json')
    expect(toast.success).toHaveBeenCalled()
  })

  it('tells the user when the export fails', async () => {
    exportMyData.mockRejectedValue(new Error('Network Error'))
    const user = userEvent.setup()
    renderSection()
    await user.click(screen.getByRole('button', { name: 'Download my data' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalled())
    expect(downloadBlob).not.toHaveBeenCalled()
  })

  it('does not delete on the first click, and Cancel closes the dialog without deleting', async () => {
    const user = userEvent.setup()
    renderSection()
    await user.click(screen.getByRole('button', { name: 'Delete my account' }))
    expect(screen.getByRole('dialog', { name: 'Delete your account?' })).toBeInTheDocument()
    expect(requestDeletion).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(requestDeletion).not.toHaveBeenCalled()
  })

  it('keeps the confirm button disabled until a password is typed, and Escape cancels', async () => {
    const user = userEvent.setup()
    renderSection()
    await user.click(screen.getByRole('button', { name: 'Delete my account' }))
    const confirm = screen.getAllByRole('button', { name: 'Delete my account' }).find((b) => b.closest('[role="dialog"]'))
    expect(confirm).toBeDisabled()
    await user.type(screen.getByLabelText('Enter your password to confirm'), 'x')
    expect(confirm).toBeEnabled()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('schedules deletion with the password, then signs the user out', async () => {
    requestDeletion.mockResolvedValue({ scheduled_for: '2027-01-01T00:00:00Z', grace_days: 14 })
    signOut.mockResolvedValue(undefined)
    const user = userEvent.setup()
    renderSection()
    await user.click(screen.getByRole('button', { name: 'Delete my account' }))
    await user.type(screen.getByLabelText('Enter your password to confirm'), 'my passphrase')
    await user.click(screen.getAllByRole('button', { name: 'Delete my account' }).find((b) => b.closest('[role="dialog"]'))!)
    await waitFor(() => expect(signOut).toHaveBeenCalled())
    expect(requestDeletion).toHaveBeenCalledWith('my passphrase')
    expect(toast.info).toHaveBeenCalled()
  })

  it('shows a wrong password next to the field and does not sign out', async () => {
    requestDeletion.mockRejectedValue(normalizeApiError(apiFailure(401, 'invalid_password')))
    const user = userEvent.setup()
    renderSection()
    await user.click(screen.getByRole('button', { name: 'Delete my account' }))
    await user.type(screen.getByLabelText('Enter your password to confirm'), 'wrong')
    await user.click(screen.getAllByRole('button', { name: 'Delete my account' }).find((b) => b.closest('[role="dialog"]'))!)
    expect(await screen.findByText('That password is not correct.')).toBeInTheDocument()
    expect(signOut).not.toHaveBeenCalled()
  })

  it('does not ask for a password when the account has none (Google sign-in)', async () => {
    currentUser = makeUser({ has_password: false })
    requestDeletion.mockResolvedValue({ scheduled_for: '2027-01-01T00:00:00Z', grace_days: 14 })
    signOut.mockResolvedValue(undefined)
    const user = userEvent.setup()
    renderSection()
    await user.click(screen.getByRole('button', { name: 'Delete my account' }))
    expect(screen.queryByLabelText('Enter your password to confirm')).not.toBeInTheDocument()
    await user.click(screen.getAllByRole('button', { name: 'Delete my account' }).find((b) => b.closest('[role="dialog"]'))!)
    await waitFor(() => expect(requestDeletion).toHaveBeenCalledWith(null))
  })
})
