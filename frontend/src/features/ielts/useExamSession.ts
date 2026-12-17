import { useCallback, useEffect, useRef, useState } from 'react'

import { getTest } from '../../services/ieltsApi'
import type { MockTestView } from '../../types/ielts'
import { clockOffsetMs } from '../../utils/examClock'
import { normalizeApiError } from '../../utils/errors'
import { isActive } from '../../utils/ielts'

const POLL_MS = 10_000

/**
 * The test as the server sees it. Every server reply replaces the view, and the offset between the
 * device clock and the server clock is recomputed each time. While the test is running the view is
 * also refreshed on a timer and when the tab becomes visible again, so a sleeping laptop catches up.
 */
export function useExamSession(testId: string) {
  const [view, setView] = useState<MockTestView | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [offsetMs, setOffsetMs] = useState(0)
  const alive = useRef(true)

  const accept = useCallback((next: MockTestView) => {
    setOffsetMs(clockOffsetMs(next.server_time, Date.now()))
    setView(next)
    setError(null)
  }, [])

  const refresh = useCallback(async () => {
    try {
      const next = await getTest(testId)
      if (alive.current) accept(next)
    } catch (e) {
      if (alive.current) setError(normalizeApiError(e).message)
    }
  }, [testId, accept])

  useEffect(() => {
    alive.current = true
    void refresh()
    return () => {
      alive.current = false
    }
  }, [refresh])

  const active = view !== null && isActive(view.phase)
  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => void refresh(), POLL_MS)
    const onVisible = () => document.visibilityState === 'visible' && void refresh()
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [active, refresh])

  return { view, error, offsetMs, accept, refresh }
}
