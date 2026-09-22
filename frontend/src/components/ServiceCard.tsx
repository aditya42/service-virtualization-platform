import { CheckCircle2, Copy, ExternalLink, ServerCog } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api } from '../api/client'
import type { Scenario, ServiceDependency, ServiceMode } from '../types'
import { ModeBadge } from './ModeBadge'

interface Props {
  service: ServiceDependency
  onUpdated: (service: ServiceDependency) => void
}

export function ServiceCard({ service, onUpdated }: Props) {
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [mode, setMode] = useState<ServiceMode>(service.mode)
  const [scenarioId, setScenarioId] = useState<number | null>(service.active_scenario_id)
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    api.scenarios(service.id).then(setScenarios).catch(console.error)
  }, [service.id])

  useEffect(() => {
    setMode(service.mode)
    setScenarioId(service.active_scenario_id)
  }, [service])

  const endpoint = useMemo(() => `${window.location.origin.replace(':5173', ':8000')}/api/virtual/${service.key}`, [service.key])
  const dirty = mode !== service.mode || scenarioId !== service.active_scenario_id

  async function save() {
    setBusy(true)
    try {
      const updated = await api.activate(service.id, mode, scenarioId)
      onUpdated(updated)
    } finally {
      setBusy(false)
    }
  }

  async function copyEndpoint() {
    await navigator.clipboard.writeText(endpoint)
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1200)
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
            {scenario.name} · HTTP {scenario.status_code} · {scenario.delay_ms}ms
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

      <div className="service-card-footer">
        <span>{service.scenario_count} scenarios</span>
        <button type="button" className="primary-button compact" disabled={!dirty || busy} onClick={save}>
          {busy ? 'Applying…' : 'Apply'}
        </button>
      </div>
    </article>
  )
}
