import { useEffect, useState } from 'react'

import { clockAnnouncement, formatClock } from '../../utils/examClock'

/**
 * The time left, large for sighted users. Screen readers are told only at a few milestones, because a
 * value that changes every second would be read out all the time.
 */
export function Countdown({ secondsLeft, label }: { secondsLeft: number | null; label: string }) {
  const [announcement, setAnnouncement] = useState('')
  useEffect(() => {
    const message = clockAnnouncement(secondsLeft)
    if (message) setAnnouncement(message)
  }, [secondsLeft])

  if (secondsLeft === null) return null
  return (
    <div className="exam-countdown-wrap">
      <div className="text-muted-sm small">{label}</div>
      <div
        className={`exam-countdown ${secondsLeft <= 10 ? 'exam-countdown-low' : ''}`}
        role="timer"
        aria-live="off"
        aria-label={`${label}: ${formatClock(secondsLeft)}`}
      >
        {formatClock(secondsLeft)}
      </div>
      <div className="visually-hidden" role="status">
        {announcement}
      </div>
    </div>
  )
}
