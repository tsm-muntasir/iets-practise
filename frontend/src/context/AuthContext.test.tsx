import { act, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { makeUser } from '../test/helpers'
import { AuthProvider, useAuth } from './AuthContext'

const restoreSession = vi.fn()
const fetchMe = vi.fn()
const login = vi.fn()
const logout = vi.fn()
let endedListener: (() => void) | null = null

vi.mock('../services/authApi', () => ({
  restoreSession: () => restoreSession(),
  fetchMe: () => fetchMe(),
  login: (...a: unknown[]) => login(...a),
  logout: () => logout(),
  completeGoogle: vi.fn(),
}))
vi.mock('../services/apiClient', () => ({
  tokens: {
    onSessionEnded: (listener: () => void) => {
      endedListener = listener
      return () => {
        endedListener = null
      }
    },
  },
}))

function Probe() {
  const { status, user, sessionEnded, signIn, signOut } = useAuth()
  return (
    <div>
      <div data-testid="status">{status}</div>
      <div data-testid="user">{user?.email ?? 'none'}</div>
      <div data-testid="ended">{String(sessionEnded)}</div>
      <button onClick={() => void signIn('ada@example.com', 'pw')}>sign in</button>
      <button onClick={() => void signOut()}>sign out</button>
    </div>
  )
}

const renderProvider = () =>
  render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  )

describe('AuthProvider', () => {
  beforeEach(() => {
    restoreSession.mockReset()
    fetchMe.mockReset()
    login.mockReset()
    logout.mockReset()
    endedListener = null
  })

  it('restores an existing session on load', async () => {
    restoreSession.mockResolvedValue(true)
    fetchMe.mockResolvedValue(makeUser())
    renderProvider()
    expect(screen.getByTestId('status')).toHaveTextContent('loading')
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('authenticated'))
    expect(screen.getByTestId('user')).toHaveTextContent('ada@example.com')
  })

  it('becomes anonymous when there is no valid refresh cookie', async () => {
    restoreSession.mockResolvedValue(false)
    renderProvider()
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('anonymous'))
    expect(fetchMe).not.toHaveBeenCalled()
  })

  it('becomes anonymous if the profile cannot be loaded after a restore', async () => {
    restoreSession.mockResolvedValue(true)
    fetchMe.mockRejectedValue(new Error('boom'))
    renderProvider()
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('anonymous'))
  })

  it('drops the user and flags an ended session when the server ends it', async () => {
    restoreSession.mockResolvedValue(true)
    fetchMe.mockResolvedValue(makeUser())
    renderProvider()
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('authenticated'))

    act(() => endedListener?.())

    expect(screen.getByTestId('status')).toHaveTextContent('anonymous')
    expect(screen.getByTestId('user')).toHaveTextContent('none')
    expect(screen.getByTestId('ended')).toHaveTextContent('true')
  })

  it('does not tell a first-time visitor that their session ended', async () => {
    let finishRestore!: (restored: boolean) => void
    restoreSession.mockReturnValue(new Promise<boolean>((resolve) => (finishRestore = resolve)))
    renderProvider()
    // The failed silent refresh notifies listeners while the app is still loading.
    act(() => endedListener?.())
    finishRestore(false)
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('anonymous'))
    expect(screen.getByTestId('ended')).toHaveTextContent('false')
  })

  it('clears the ended flag after a fresh sign-in', async () => {
    restoreSession.mockResolvedValue(true)
    login.mockResolvedValue(undefined)
    fetchMe.mockResolvedValue(makeUser())
    renderProvider()
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('authenticated'))
    act(() => endedListener?.())
    expect(screen.getByTestId('ended')).toHaveTextContent('true')

    act(() => screen.getByText('sign in').click())
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('authenticated'))
    expect(screen.getByTestId('ended')).toHaveTextContent('false')
  })

  it('signs out locally even if the logout request fails', async () => {
    restoreSession.mockResolvedValue(true)
    fetchMe.mockResolvedValue(makeUser())
    logout.mockRejectedValue(new Error('offline'))
    renderProvider()
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('authenticated'))
    act(() => screen.getByText('sign out').click())
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('anonymous'))
  })
})
