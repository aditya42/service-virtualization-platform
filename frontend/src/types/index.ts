export type ServiceMode = 'REAL' | 'MOCK' | 'FAULT'
export type FaultType = 'NONE' | 'TIMEOUT' | 'CONNECTION_RESET' | 'HTTP_ERROR'

export interface Scenario {
  id: number
  service_id: number
  key: string
  name: string
  description: string
  match_method: string
  match_path: string
  status_code: number
  delay_ms: number
  jitter_ms: number
  version: number
  match_headers: Record<string, string>
  match_query: Record<string, string>
  match_json: unknown
  contract: string | null
  sequence: Partial<Pick<Scenario, 'status_code' | 'delay_ms' | 'jitter_ms' | 'response_headers' | 'response_body' | 'fault_type'>>[]
  response_headers: Record<string, string>
  response_body: unknown
  fault_type: FaultType
  created_at: string
  updated_at: string
}

export interface ServiceDependency {
  id: number
  key: string
  name: string
  description: string
  real_base_url: string | null
  mode: ServiceMode
  enabled: boolean
  active_scenario_id: number | null
  active_scenario: Scenario | null
  scenario_count: number
}

export interface AuditEvent {
  id: number
  service_key: string
  action: string
  details: Record<string, unknown>
  created_at: string
}

export interface ContractReport {
  passed: boolean
  checked: number
  scenarios: {
    service: string
    key: string
    status: 'passed' | 'failed' | 'unbound'
    errors: string[]
  }[]
}
