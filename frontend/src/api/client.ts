import type { AuditEvent, Scenario, ServiceDependency, ServiceMode } from '../types'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? '/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  })

  if (!response.ok) {
    const detail = await response.json().catch(() => ({}))
    throw new Error(detail.detail ?? `Request failed: ${response.status}`)
  }

  return response.json() as Promise<T>
}

export const api = {
  services: () => request<ServiceDependency[]>('/services'),
  scenarios: (serviceId: number) => request<Scenario[]>(`/services/${serviceId}/scenarios`),
  activate: (serviceId: number, mode: ServiceMode, scenarioId: number | null) =>
    request<ServiceDependency>(`/services/${serviceId}/activate`, {
      method: 'POST',
      body: JSON.stringify({ mode, scenario_id: scenarioId }),
    }),
  audit: () => request<AuditEvent[]>('/audit?limit=30'),
  createScenario: (serviceId: number, payload: Partial<Scenario>) =>
    request<Scenario>(`/services/${serviceId}/scenarios`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
}
