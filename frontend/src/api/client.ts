import type { AuditEvent, ContractReport, Scenario, ServiceDependency, ServiceMode } from '../types'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? '/api'

async function request<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    method,
    ...(data === undefined ? {} : {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  })
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}))
    if (Array.isArray(detail)) {
      throw new Error(detail.map(d => `${d.loc.slice(1).join('.') || 'Scenario'} · ${d.msg}`).join(' · '))
    }
    throw new Error(detail ?? `Request failed (HTTP ${response.status})`)
  }
  return response.json() as Promise<T>
}

export const api = {
  services: () => request<ServiceDependency[]>('/services'),
  scenarios: (id: number) => request<Scenario[]>(`/services/${id}/scenarios`),
  activate: (id: number, mode: ServiceMode, scenario_id: number | null) =>
    request<ServiceDependency>(`/services/${id}/activate`, 'POST', { mode, scenario_id }),
  endpoint: (key: string) => new URL(`${API_BASE}/virtual/${key}`, window.location.origin).href,
  audit: () => request<AuditEvent[]>('/audit?limit=30'),
  check: () => request<ContractReport>('/contracts/check'),
  versions: (id: number) => request<Scenario[]>(`/scenarios/${id}/versions`),
  restore: (s: Scenario, version: number) =>
    request<Scenario>(`/scenarios/${s.id}/versions/${version}/restore?expected_version=${s.version}`, 'POST'),
  reset: (id: number, session: string) =>
    request<{reset: boolean}>(`/scenarios/${id}/reset?session=${encodeURIComponent(session)}`, 'POST'),
  wiremock: (id: number, version: number) => `${API_BASE}/scenarios/${id}/wiremock?version=${version}`,
  createScenario: (id: number, payload: Partial<Scenario>) =>
    request<Scenario>(`/services/${id}/scenarios`, 'POST', payload),
  updateScenario: (s: Scenario, payload: Partial<Scenario>) =>
    request<Scenario>(`/scenarios/${s.id}`, 'PATCH', { ...payload, expected_version: s.version }),
}
