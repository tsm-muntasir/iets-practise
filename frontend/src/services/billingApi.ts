import type { MessageResponse } from '../types/api'
import type { CurrentSubscription, ManualOrder, PaymentRow } from '../types/billing'
import { http } from './apiClient'

export async function fetchCurrentSubscription(): Promise<CurrentSubscription> {
  return (await http.get<CurrentSubscription>('/subscriptions/current')).data
}

export async function fetchPayments(): Promise<PaymentRow[]> {
  return (await http.get<PaymentRow[]>('/subscriptions/payments')).data
}

/** Returns the address of the payment provider's hosted page. Nothing is granted by calling this. */
export async function startCheckout(planCode: string, interval: 'month' | 'year'): Promise<string> {
  return (await http.post<{ url: string }>('/subscriptions/checkout', { plan_code: planCode, interval })).data.url
}

export async function openBillingPortal(): Promise<string> {
  return (await http.post<{ url: string }>('/subscriptions/portal')).data.url
}

export async function cancelSubscription(): Promise<MessageResponse> {
  return (await http.post<MessageResponse>('/subscriptions/cancel')).data
}

export async function createManualOrder(planCode: string, durationDays: number): Promise<ManualOrder> {
  return (await http.post<ManualOrder>('/subscriptions/manual-orders', { plan_code: planCode, duration_days: durationDays })).data
}

export async function submitManualOrder(orderId: string, transactionId: string): Promise<ManualOrder> {
  return (await http.post<ManualOrder>(`/subscriptions/manual-orders/${orderId}/submit`, { transaction_id: transactionId })).data
}

export async function withdrawManualOrder(orderId: string): Promise<MessageResponse> {
  return (await http.post<MessageResponse>(`/subscriptions/manual-orders/${orderId}/withdraw`)).data
}
