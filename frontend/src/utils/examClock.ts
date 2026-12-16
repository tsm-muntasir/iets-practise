/**
 * The exam clock belongs to the server. The browser only displays it, measured against the
 * server's own time so a wrong device clock does not change the countdown.
 */

/** Milliseconds to add to this device's clock to get the server's clock. */
export function clockOffsetMs(serverTimeIso: string, receivedAtMs: number): number {
  const server = Date.parse(serverTimeIso)
  return Number.isNaN(server) ? 0 : server - receivedAtMs
}

/** Whole seconds left until `deadlineIso`, never negative. `null` when there is no deadline. */
export function secondsUntil(deadlineIso: string | null, nowMs: number, offsetMs: number): number | null {
  if (deadlineIso === null) return null
  const deadline = Date.parse(deadlineIso)
  if (Number.isNaN(deadline)) return null
  return Math.max(0, Math.ceil((deadline - (nowMs + offsetMs)) / 1000))
}

/** 75 becomes "1:15". */
export function formatClock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

/** For screen readers, which should hear a few milestones and not every second. */
export function clockAnnouncement(secondsLeft: number | null): string {
  if (secondsLeft === null) return ''
  if (secondsLeft === 0) return 'Time is up.'
  if (secondsLeft === 10) return '10 seconds left.'
  if (secondsLeft === 30) return '30 seconds left.'
  if (secondsLeft === 60) return '1 minute left.'
  return ''
}
