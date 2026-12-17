import { CheckCircle2, Copy, ExternalLink, ServerCog } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Scenario, ServiceDependency, ServiceMode } from '../types'
import { ModeBadge } from './ModeBadge'

interface Props {
  service: ServiceDependency
  scenarios: Scenario[]
  onEdit: (serviceId: number, scenarioId: number) => void
  onUpdated: (service: ServiceDependency) => void
}

export function ServiceCard({ service, scenarios, onEdit, onUpdated }: Props) {
  const [error, setError] = useState('')
  const [mode, setMode] = useState<ServiceMode>(service.mode)
  const [scenarioId, setScenarioId] = useState<number | null>(service.active_scenario_id)
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    setMode(service.mode)
    setScenarioId(service.active_scenario_id)
  }, [service])

  const endpoint = api.endpoint(service.key)
  const scenario = scenarios.find(s => s.id === scenarioId)
  const dirty = mode !== service.mode || scenarioId !== service.active_scenario_id

  async function save() {
    setBusy(true)
    setError('')
    try {
      const updated = await api.activate(service.id, mode, scenarioId)
      onUpdated(updated)
    } catch (err) {
      setError(String(err))
    } finally {
      setBusy(false)
    }
  }

  async function copyEndpoint() {
    try {
      await navigator.clipboard.writeText(endpoint)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1200)
    } catch {
      setError(`Copy this URL manually · ${endpoint}`)
    }
  }

  return (
    <article className="service-card">
      <div className="service-card-head">
        <div className="service-icon"><ServerCog size={20} /></div>
        <div className="service-title-wrap">
          <div className="service-title-line">
            <h3>{service.name}</h3>
            <ModeBadge mode={service.mode} />
          </div>
          <p>{service.description}</p>
        </div>
      </div>

      <div className="mode-switcher" aria-label={`${service.name} mode`}>
        {(['MOCK', 'REAL', 'FAULT'] as ServiceMode[]).map((item) => (
          <button
            type="button"
            key={item}
            className={mode === item ? 'active' : ''}
            onClick={() => setMode(item)}
            disabled={item === 'REAL' && !service.real_base_url}
            title={item === 'REAL' && !service.real_base_url ? 'Configure a real upstream URL first' : undefined}
          >
            {item}
          </button>
        ))}
      </div>

      <label className="field-label" htmlFor={`scenario-${service.id}`}>Active scenario</label>
      <select
        id={`scenario-${service.id}`}
        value={scenarioId ?? ''}
        onChange={(event) => setScenarioId(Number(event.target.value))}
        disabled={mode === 'REAL'}
      >
        <option value="" disabled>Select a scenario</option>
        {scenarios.map((scenario) => (
          <option key={scenario.id} value={scenario.id}>
            {scenario.name} · v{scenario.version} · HTTP {scenario.status_code}
          </option>
        ))}
      </select>

      {mode === 'REAL' && (
        <div className="real-target">
          <ExternalLink size={14} />
          <span>{service.real_base_url || 'No real upstream configured'}</span>
        </div>
      )}

      <div className="endpoint-row">
        <code>/api/virtual/{service.key}</code>
        <button type="button" className="icon-button" onClick={copyEndpoint} title="Copy virtual endpoint">
          {copied ? <CheckCircle2 size={16} /> : <Copy size={16} />}
        </button>
      </div>

      {error && <p role="alert">{error}</p>}
      <div className="service-card-footer">
        <span>{scenario ? [scenario, ...scenario.sequence].map(s => (s.delay_ms ?? 0) + ' ms').join(' → ') : 'No scenario'}</span>
        <button type="button" className="secondary-button" onClick={() => onEdit(service.id, scenarioId ?? 0)}>
          {scenario ? 'Edit' : 'Create'}
        </button>
        <button type="button" className="primary-button compact" disabled={!dirty || busy} onClick={save}>
          {busy ? 'Applying…' : 'Apply'}
        </button>
      </div>
    </article>
  )
}
