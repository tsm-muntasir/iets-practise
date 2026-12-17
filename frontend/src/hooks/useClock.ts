import { useEffect, useState } from 'react'

import { secondsUntil } from '../utils/examClock'

/** Seconds left until `deadlineIso` on the server's clock. Updates four times a second. */
export function useSecondsLeft(deadlineIso: string | null, offsetMs: number): number | null {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (deadlineIso === null) return
    setNow(Date.now())
    const timer = setInterval(() => setNow(Date.now()), 250)
    return () => clearInterval(timer)
  }, [deadlineIso])
  return secondsUntil(deadlineIso, now, offsetMs)
}
