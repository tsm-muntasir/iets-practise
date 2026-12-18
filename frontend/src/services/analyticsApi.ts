import type { Comparison, History, Overview, Progress, Report } from '../types/analytics'
import { http } from './apiClient'

export async function fetchOverview(): Promise<Overview> {
  return (await http.get<Overview>('/analytics/overview')).data
}

export async function fetchProgress(weeks = 12): Promise<Progress> {
  return (await http.get<Progress>('/analytics/progress', { params: { weeks } })).data
}

export async function fetchReport(kind: 'weekly' | 'monthly', anchor: string | null): Promise<Report> {
  const params = anchor ? (kind === 'weekly' ? { week: anchor } : { month: anchor.slice(0, 7) }) : {}
  return (await http.get<Report>(`/analytics/report/${kind}`, { params })).data
}

export async function fetchHistory(kind: string | null, offset: number, limit = 20): Promise<History> {
  return (await http.get<History>('/analytics/history', { params: { ...(kind ? { kind } : {}), offset, limit } })).data
}

export async function fetchComparison(first: string, second: string): Promise<Comparison> {
  return (await http.get<Comparison>('/analytics/compare', { params: { first, second } })).data
}
