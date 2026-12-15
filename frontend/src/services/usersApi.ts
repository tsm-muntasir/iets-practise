import type {
  Allowance,
  DeletionScheduled,
  Me,
  MyPlan,
  OnboardingBody,
  Preferences,
  PreferencesPatch,
  ProfilePatch,
} from '../types/api'
import { http } from './apiClient'

export async function updateProfile(patch: ProfilePatch): Promise<Me> {
  return (await http.patch<Me>('/users/me', patch)).data
}

export async function completeOnboarding(body: OnboardingBody): Promise<Me> {
  return (await http.put<Me>('/users/me/onboarding', body)).data
}

export async function updatePreferences(patch: PreferencesPatch): Promise<Preferences> {
  return (await http.patch<Preferences>('/users/me/preferences', patch)).data
}

export async function fetchMyPlan(): Promise<MyPlan> {
  return (await http.get<MyPlan>('/users/me/plan')).data
}

export async function requestDeletion(password: string | null): Promise<DeletionScheduled> {
  return (await http.post<DeletionScheduled>('/users/me/delete-request', { password, confirm: true })).data
}

/** Returns the export as a Blob so the browser can save it as a file. */
export async function exportMyData(): Promise<Blob> {
  const response = await http.post<Blob>('/users/me/export', null, { responseType: 'blob' })
  return response.data
}

export async function fetchAllowances(): Promise<Allowance[]> {
  return (await http.get<{ allowances: Allowance[] }>('/usage/allowances')).data.allowances
}
