import { Plus, WandSparkles } from 'lucide-react'
import { FormEvent, useMemo, useState } from 'react'
import { api } from '../api/client'
import type { FaultType, ServiceDependency } from '../types'

interface Props {
  services: ServiceDependency[]
  onCreated: () => void
}

export function ScenarioStudio({ services, onCreated }: Props) {
  const [serviceId, setServiceId] = useState<number>(services[0]?.id ?? 0)
  const [name, setName] = useState('')
  const [key, setKey] = useState('')
  const [method, setMethod] = useState('*')
  const [path, setPath] = useState('*')
  const [status, setStatus] = useState(200)
  const [delay, setDelay] = useState(0)
  const [faultType, setFaultType] = useState<FaultType>('NONE')
  const [body, setBody] = useState('{\n  "status": "OK"\n}')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  const selectedService = useMemo(() => services.find((service) => service.id === serviceId), [services, serviceId])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!serviceId || !name.trim() || !key.trim()) return
    setBusy(true)
    setMessage('')
    try {
      const responseBody = JSON.parse(body)
      await api.createScenario(serviceId, {
        key: key.trim(),
        name: name.trim(),
        description: `Scenario for ${selectedService?.name ?? 'service'}`,
        match_method: method.trim().toUpperCase() || '*',
        match_path: path.trim() || '*',
        status_code: status,
        delay_ms: delay,
        response_headers: {},
        response_body: responseBody,
        fault_type: faultType,
      })
      setMessage('Scenario created. It is now available in the service card selector.')
      setName('')
      setKey('')
      onCreated()
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Unable to create scenario')
    } finally {
      setBusy(false)
    }
  }

  if (!services.length) return null

  return (
    <section className="panel studio-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Reusable mocks</p>
          <h2>Scenario studio</h2>
        </div>
        <span className="subtle"><WandSparkles size={14} /> Define deterministic behavior without code changes</span>
      </div>

      <form className="scenario-form" onSubmit={submit}>
        <label><span>Service</span><select value={serviceId} onChange={(e) => setServiceId(Number(e.target.value))}>{services.map((service) => <option key={service.id} value={service.id}>{service.name}</option>)}</select></label>
        <label><span>Scenario name</span><input value={name} onChange={(e) => setName(e.target.value)} placeholder="Partial Authorization" required /></label>
        <label><span>Scenario key</span><input value={key} onChange={(e) => setKey(e.target.value)} placeholder="partial-auth" required /></label>
        <label><span>Method</span><input value={method} onChange={(e) => setMethod(e.target.value)} placeholder="POST or *" /></label>
        <label><span>Path matcher</span><input value={path} onChange={(e) => setPath(e.target.value)} placeholder="/authorize or *" /></label>
        <label><span>HTTP status</span><input type="number" min="100" max="599" value={status} onChange={(e) => setStatus(Number(e.target.value))} /></label>
        <label><span>Delay (ms)</span><input type="number" min="0" value={delay} onChange={(e) => setDelay(Number(e.target.value))} /></label>
        <label><span>Fault</span><select value={faultType} onChange={(e) => setFaultType(e.target.value as FaultType)}><option>NONE</option><option>TIMEOUT</option><option>CONNECTION_RESET</option><option>HTTP_ERROR</option></select></label>
        <label className="body-field"><span>JSON response body</span><textarea rows={7} value={body} onChange={(e) => setBody(e.target.value)} spellCheck={false} /></label>
        <div className="studio-actions">
          <span className="studio-message">{message}</span>
          <button type="submit" className="primary-button" disabled={busy}><Plus size={15} />{busy ? 'Creating…' : 'Create scenario'}</button>
        </div>
      </form>
    </section>
  )
}
