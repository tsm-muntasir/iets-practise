import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'

import * as authApi from '../services/authApi'
import { tokens } from '../services/apiClient'
import type { Me } from '../types/api'

type AuthStatus = 'loading' | 'authenticated' | 'anonymous'

interface AuthValue {
  status: AuthStatus
  user: Me | null
  /** True when a signed-in session was ended by the server (expired, revoked, or reused). */
  sessionEnded: boolean
  signIn: (email: string, password: string) => Promise<void>
  signInWithGoogle: (code: string, state: string) => Promise<void>
  signOut: () => Promise<void>
  reloadUser: () => Promise<void>
  clearSessionEnded: () => void
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [user, setUser] = useState<Me | null>(null)
  const [sessionEnded, setSessionEnded] = useState(false)
  // The session-ended listener is registered once, so it reads the latest status through a ref.
  const statusRef = useRef<AuthStatus>('loading')
  useEffect(() => {
    statusRef.current = status
  }, [status])

  const loadUser = useCallback(async () => {
    setUser(await authApi.fetchMe())
    setStatus('authenticated')
  }, [])

  // On first load, memory is empty but the refresh cookie may still be valid.
  useEffect(() => {
    let cancelled = false
    void (async () => {
      const restored = await authApi.restoreSession()
      if (cancelled) return
      if (!restored) {
        setStatus('anonymous')
        return
      }
      try {
        await loadUser()
      } catch {
        if (!cancelled) setStatus('anonymous')
      }
    })()
    return () => {
      cancelled = true
    }
  }, [loadUser])

  // A refresh that proves the session is over sends the user back to the login page. The message
  // "your session has ended" is only right for someone who was signed in. A first-time visitor
  // whose silent restore finds no session is simply signed out.
  useEffect(
    () =>
      tokens.onSessionEnded(() => {
        const wasSignedIn = statusRef.current === 'authenticated'
        setUser(null)
        setStatus('anonymous')
        if (wasSignedIn) setSessionEnded(true)
      }),
    [],
  )

  const signIn = useCallback(
    async (email: string, password: string) => {
      await authApi.login(email, password)
      setSessionEnded(false)
      await loadUser()
    },
    [loadUser],
  )

  const signInWithGoogle = useCallback(
    async (code: string, state: string) => {
      await authApi.completeGoogle(code, state)
      setSessionEnded(false)
      await loadUser()
    },
    [loadUser],
  )

  // Always completes locally. If the server could not be told (offline), the refresh cookie
  // simply expires on its own, and there is nothing the user could do about the failure.
  const signOut = useCallback(async () => {
    try {
      await authApi.logout()
    } catch {
      // intentionally ignored, see above
    }
    setUser(null)
    setStatus('anonymous')
  }, [])

  const value = useMemo<AuthValue>(
    () => ({
      status,
      user,
      sessionEnded,
      signIn,
      signInWithGoogle,
      signOut,
      reloadUser: loadUser,
      clearSessionEnded: () => setSessionEnded(false),
    }),
    [status, user, sessionEnded, signIn, signInWithGoogle, signOut, loadUser],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
