import { useCallback, useEffect, useRef, useState } from 'react'

import { getReport } from '../../services/ieltsApi'
import type { ReportResponse } from '../../types/ielts'
import { normalizeApiError } from '../../utils/errors'
import { reportIsSettled } from '../../utils/ielts'

const POLL_MS = 3000
const GIVE_UP_AFTER_MS = 10 * 60 * 1000

/** Loads the report and keeps asking until it is ready, has failed, or ten minutes have passed. */
export function useReport(testId: string) {
  const [report, setReport] = useState<ReportResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [timedOut, setTimedOut] = useState(false)
  const alive = useRef(true)
  const startedAt = useRef(Date.now())

  const load = useCallback(async () => {
    try {
      const next = await getReport(testId)
      if (!alive.current) return
      setReport(next)
      setError(null)
    } catch (e) {
      if (alive.current) setError(normalizeApiError(e).message)
    }
  }, [testId])

  useEffect(() => {
    alive.current = true
    startedAt.current = Date.now()
    void load()
    return () => {
      alive.current = false
    }
  }, [load])

  const waiting = report !== null && !reportIsSettled(report.status)
  useEffect(() => {
    if (!waiting) return
    const timer = setInterval(() => {
      if (Date.now() - startedAt.current > GIVE_UP_AFTER_MS) {
        setTimedOut(true)
        clearInterval(timer)
        return
      }
      void load()
    }, POLL_MS)
    return () => clearInterval(timer)
  }, [waiting, load])

  return { report, error, timedOut, reload: load }
}
