import type { Goal, Me } from '../types/api'
import { GOALS, LEVELS } from './onboarding'

export function firstName(fullName: string): string {
  return fullName.trim().split(/\s+/)[0] ?? ''
}

export function greeting(name: string, hour: number): string {
  const part = hour < 5 ? 'Hello' : hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
  return name ? `${part}, ${name}` : part
}

/** Whole days from `now` to an ISO date (YYYY-MM-DD), by calendar date. Negative means the date has passed. */
export function daysUntil(isoDate: string, now: Date): number {
  const [y, m, d] = isoDate.split('-').map(Number)
  if (!y || !m || !d) return Number.NaN
  const target = Date.UTC(y, m - 1, d)
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())
  return Math.round((target - today) / 86_400_000)
}

export function examCountdown(isoDate: string | null, now: Date): string | null {
  if (!isoDate) return null
  const days = daysUntil(isoDate, now)
  if (Number.isNaN(days)) return null
  if (days < 0) return 'Your exam date has passed'
  if (days === 0) return 'Your exam is today'
  if (days === 1) return 'Your exam is tomorrow'
  if (days < 14) return `${days} days until your exam`
  const weeks = Math.round(days / 7)
  return `${weeks} weeks until your exam (${days} days)`
}

export function levelLabel(level: Me['profile']['current_level']): string {
  return LEVELS.find((l) => l.value === level)?.label ?? 'Not set'
}

export function goalLabels(goals: Goal[]): string[] {
  return goals.map((g) => GOALS.find((x) => x.value === g)?.label ?? g)
}

export interface NextStep {
  id: string
  title: string
  detail: string
  to: string
  priority: number
}

/**
 * Next steps come only from facts we hold: what the account is missing, and the goals the learner
 * chose. There is no practice data yet, so nothing here pretends to know their weaknesses.
 */
export function nextSteps(me: Me): NextStep[] {
  const steps: NextStep[] = []
  if (!me.email_verified) {
    steps.push({ id: 'verify', title: 'Confirm your email address', detail: 'Some features need a confirmed address.', to: '/app/settings', priority: 1 })
  }
  if (!me.onboarding_completed) {
    steps.push({ id: 'onboarding', title: 'Finish setting up your learning plan', detail: 'It takes about two minutes.', to: '/app/onboarding', priority: 0 })
  } else {
    if (me.goals.includes('ielts_speaking')) {
      steps.push({ id: 'mock', title: 'Take an IELTS speaking mock test', detail: 'Available in a coming release.', to: '/app/ielts', priority: 5 })
    }
    if (me.goals.includes('conversation') || me.goals.includes('job_interview') || me.goals.includes('fluency')) {
      steps.push({ id: 'tutor', title: 'Talk with the AI tutor', detail: 'Available in a coming release.', to: '/app/tutor', priority: 6 })
    }
    if (me.goals.includes('pronunciation')) {
      steps.push({ id: 'pron', title: 'Practise pronunciation', detail: 'Available in a coming release.', to: '/app/pronunciation', priority: 7 })
    }
    if (me.goals.includes('grammar')) {
      steps.push({ id: 'grammar', title: 'Work on grammar', detail: 'Available in a coming release.', to: '/app/grammar', priority: 8 })
    }
    if (me.goals.includes('vocabulary')) {
      steps.push({ id: 'vocab', title: 'Build your vocabulary', detail: 'Available in a coming release.', to: '/app/vocabulary', priority: 9 })
    }
  }
  return steps.sort((a, b) => a.priority - b.priority)
}

/** What the daily goal means in plain words. */
export function dailyGoalText(minutes: number | null): string {
  if (!minutes) return 'Not set'
  return minutes === 60 ? '1 hour a day' : `${minutes} minutes a day`
}

/** Target band shown as a number, or a prompt. Never invents a current band. */
export function targetBandText(band: string | null): string {
  if (!band) return 'Not set'
  const n = Number(band)
  return Number.isFinite(n) ? n.toFixed(1) : 'Not set'
}
