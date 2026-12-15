import type { MessageResponse, PlansResponse } from '../types/api'
import { http } from './apiClient'

export async function fetchPlans(): Promise<PlansResponse> {
  return (await http.get<PlansResponse>('/plans')).data
}

export interface ContactBody {
  name: string
  email: string
  message: string
  website: string
}

export async function sendContact(body: ContactBody): Promise<MessageResponse> {
  return (await http.post<MessageResponse>('/contact', body)).data
}
