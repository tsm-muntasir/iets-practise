import type { Accent, IeltsModule } from '../types/api'
import type { ExamStatus, MockTestSummary, MockTestView, ReportResponse } from '../types/ielts'
import { http } from './apiClient'

export async function fetchExamStatus(): Promise<ExamStatus> {
  return (await http.get<ExamStatus>('/ielts/status')).data
}

export async function startTest(module: IeltsModule, accent: Accent | null): Promise<MockTestView> {
  return (await http.post<MockTestView>('/ielts/tests', { module, accent })).data
}

export async function listTests(): Promise<MockTestSummary[]> {
  return (await http.get<{ tests: MockTestSummary[] }>('/ielts/tests')).data.tests
}

export async function getTest(id: string): Promise<MockTestView> {
  return (await http.get<MockTestView>(`/ielts/tests/${id}`)).data
}

export async function saveNotes(id: string, notes: string): Promise<MockTestView> {
  return (await http.patch<MockTestView>(`/ielts/tests/${id}/notes`, { notes })).data
}

export async function beginSpeaking(id: string): Promise<MockTestView> {
  return (await http.post<MockTestView>(`/ielts/tests/${id}/speaking/start`)).data
}

export async function leaveTest(id: string): Promise<MockTestView> {
  return (await http.post<MockTestView>(`/ielts/tests/${id}/leave`)).data
}

/** Sends the recording as the raw request body, labelled with its own audio type. */
export async function uploadAnswer(id: string, seq: number, audio: Blob): Promise<MockTestView> {
  const response = await http.put<MockTestView>(`/ielts/tests/${id}/turns/${seq}/audio`, audio, {
    headers: { 'Content-Type': audio.type || 'audio/webm' },
    timeout: 90_000,
  })
  return response.data
}

export async function getReport(id: string): Promise<ReportResponse> {
  return (await http.get<ReportResponse>(`/ielts/tests/${id}/report`)).data
}

/** The learner's own recording, fetched with their token (an <audio> tag cannot send one). */
export async function fetchAudio(id: string, seq: number): Promise<Blob> {
  return (await http.get<Blob>(`/ielts/tests/${id}/turns/${seq}/audio`, { responseType: 'blob' })).data
}

export async function deleteAudio(id: string, seq: number): Promise<void> {
  await http.delete(`/ielts/tests/${id}/turns/${seq}/audio`)
}
