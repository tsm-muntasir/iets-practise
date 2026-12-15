import type { ReactElement } from 'react'
import { MemoryRouter, Routes, useLocation } from 'react-router-dom'
import { render } from '@testing-library/react'

import type { Me } from '../types/api'

/** Shows the current URL so tests can assert where navigation ended up. */
export function LocationProbe() {
  const location = useLocation()
  return <div data-testid="location">{location.pathname + location.search}</div>
}

export function renderAt(path: string, routes: ReactElement) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>{routes}</Routes>
      <LocationProbe />
    </MemoryRouter>,
  )
}

export function makeUser(over: Partial<Me> = {}): Me {
  return {
    id: '11111111-1111-1111-1111-111111111111',
    email: 'ada@example.com',
    email_verified: true,
    has_password: true,
    status: 'active',
    roles: ['learner'],
    profile: {
      full_name: 'Ada Lovelace',
      native_language: null,
      country: null,
      timezone: 'UTC',
      current_level: null,
      ielts_status: null,
      ielts_module: null,
      target_band: null,
      exam_date: null,
      daily_minutes: null,
      onboarding_completed_at: null,
    },
    preferences: {
      accent: 'en-GB',
      tts_voice: null,
      feedback_mode: 'natural',
      recording_retention_days: 90,
      email_reminders: true,
      reminder_time: null,
    },
    goals: [],
    onboarding_completed: false,
    created_at: '2026-12-15T00:00:00Z',
    ...over,
  }
}

export function apiFailure(status: number, code: string, message = 'Server message', details: Record<string, unknown> = {}) {
  return { response: { status, data: { error: { code, message, details } }, headers: {} } }
}
