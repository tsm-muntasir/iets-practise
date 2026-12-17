import type {
  StartTutorBody,
  TurnResult,
  TutorMode,
  TutorReportResponse,
  TutorSession,
  TutorStatus,
} from '../types/tutor'
import { http } from './apiClient'

export async function fetchTutorStatus(): Promise<TutorStatus> {
  return (await http.get<TutorStatus>('/tutor/status')).data
}

export async function fetchModes(): Promise<TutorMode[]> {
  return (await http.get<{ modes: TutorMode[] }>('/tutor/modes')).data.modes
}

export async function startSession(body: StartTutorBody): Promise<TutorSession> {
  return (await http.post<TutorSession>('/tutor/sessions', body)).data
}

export async function listSessions(): Promise<TutorSession[]> {
  return (await http.get<{ sessions: TutorSession[] }>('/tutor/sessions')).data.sessions
}

export async function getSession(id: string): Promise<TutorSession> {
  return (await http.get<TutorSession>(`/tutor/sessions/${id}`)).data
}

export async function deleteSession(id: string): Promise<void> {
  await http.delete(`/tutor/sessions/${id}`)
}

export async function sendText(id: string, text: string): Promise<TurnResult> {
  // The model call can take a while, so allow more than the default.
  return (await http.post<TurnResult>(`/tutor/sessions/${id}/turns/text`, { text }, { timeout: 60_000 })).data
}

/** What the learner said, as the raw request body labelled with its own audio type. */
export async function sendAudio(id: string, audio: Blob): Promise<TurnResult> {
  const response = await http.put<TurnResult>(`/tutor/sessions/${id}/turns/audio`, audio, {
    headers: { 'Content-Type': audio.type || 'audio/webm' },
    timeout: 90_000,
  })
  return response.data
}

export async function endSession(id: string): Promise<TutorSession> {
  return (await http.post<TutorSession>(`/tutor/sessions/${id}/end`)).data
}

export async function getFeedback(id: string): Promise<TutorReportResponse> {
  return (await http.get<TutorReportResponse>(`/tutor/sessions/${id}/report`)).data
}

/** The tutor's reply as audio, fetched with the learner's token (an <audio> tag cannot send one). */
export async function fetchSpeech(id: string, seq: number): Promise<Blob> {
  return (await http.get<Blob>(`/tutor/sessions/${id}/messages/${seq}/speech`, { responseType: 'blob' })).data
}
