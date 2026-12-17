import { useEffect, useState, type FormEvent } from 'react'
import { Download, History } from 'lucide-react'
import { api } from '../api/client'
import type { Scenario, ServiceDependency, FaultType } from '../types'

interface Props {
  services: ServiceDependency[]
  scenarios: Scenario[]
  selection?: { serviceId: number, scenarioId: number }
  onSelect: (serviceId: number, scenarioId: number) => void
  onSaved: (scenario?: Scenario) => Promise<void>
}

const pretty = (value: unknown) => JSON.stringify(value, null, 2)

function rules(s?: Scenario) {
  return {
    match_headers: s?.match_headers ?? {},
    match_query: s?.match_query ?? {},
    match_json: s?.match_json ?? null,
    response_headers: s?.response_headers ?? {},
    sequence: s?.sequence ?? [],
    contract: s?.contract ?? null,
  }
}

export function ScenarioStudio({ services, scenarios, selection, onSelect, onSaved }: Props) {
  const initial = scenarios.find(s => s.key === 'retry-once') ?? scenarios[0]
  const serviceId = selection?.serviceId ?? initial?.service_id ?? services[0]?.id
  const list = scenarios.filter(s => s.service_id === serviceId)
  const current = list.find(s => s.id === (selection?.scenarioId ?? initial?.id))
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  function choose(service: number, scenario: number) {
    setError('')
    setMessage('')
    onSelect(service, scenario)
  }

  async function run(work: () => Promise<Scenario | undefined>, success: string) {
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const saved = await work()
      await onSaved(saved)
      setMessage(saved ? `${success} · v${saved.version}` : success)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="panel" id="studio">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Scenario editor</p>
          <h2>{current ? `${current.name} · v${current.version}` : 'Create a scenario'}</h2>
        </div>
        {current && <button className="secondary-button" disabled={busy} onClick={() => choose(serviceId, 0)}>New scenario</button>}
      </div>
      <fieldset disabled={busy}>
        <div className="scenario-form studio-select">
          <label className="half"><span>Service</span>
            <select value={serviceId} onChange={e => {
              const id = Number(e.target.value)
              choose(id, scenarios.find(s => s.service_id === id)?.id ?? 0)
            }}>
              {services.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <label className="half"><span>Scenario to edit</span>
            <select value={current?.id ?? 0} onChange={e => choose(serviceId, Number(e.target.value))}>
              <option value={0}>New scenario</option>
              {list.map(s => <option key={s.id} value={s.id}>{s.key} · v{s.version}</option>)}
            </select>
          </label>
        </div>
        {serviceId && <Editor key={`${serviceId}-${current?.id}-${current?.version}`} scenario={current}
          save={read => run(() => current ? api.updateScenario(current, read()) : api.createScenario(serviceId, read()),
            current ? 'Saved' : 'Created')} />}
        {current && <HistoryPanel key={`${current.id}-${current.version}`} current={current}
          restore={v => run(() => api.restore(current, v), `Restored v${v}`)}
          reset={session => run(async () => { await api.reset(current.id, session); return undefined }, `Reset session ${session}`)} />}
      </fieldset>
      {error && <p role="alert" className="error-banner">{error}</p>}
      <div role="status" className="success">{message}</div>
    </section>
  )
}

function Editor({ scenario: s, save }: { scenario?: Scenario, save: (read: () => Partial<Scenario>) => void }) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const get = (name: string) => String(data.get(name))
    save(() => {
      const advanced = JSON.parse(get('rules'))
      if (!advanced || Array.isArray(advanced) || typeof advanced !== 'object'
        || Object.keys(advanced).some(key => !Object.hasOwn(rules(), key))) {
        throw new Error(`Rules must be an object containing only ${Object.keys(rules()).join(', ')}`)
      }
      return {
        ...rules(), ...advanced,
        ...(!s ? {key: get('key')} : {}),
        name: get('name'), description: get('description'),
        match_method: get('method'), match_path: get('path'),
        status_code: Number(get('status')), delay_ms: Number(get('delay')), jitter_ms: Number(get('jitter')),
        fault_type: get('fault') as FaultType, response_body: JSON.parse(get('body')),
      }
    })
  }

  return (
    <form className="scenario-form" onSubmit={submit}>
      <label><span>Key</span><input name="key" required disabled={!!s} defaultValue={s?.key} placeholder="slow-checkout" /></label>
      <label><span>Name</span><input name="name" required defaultValue={s?.name} placeholder="Slow checkout" /></label>
      <label><span>Method</span><select name="method" defaultValue={s?.match_method ?? '*'}>
        {['*','GET','POST','PUT','PATCH','DELETE','OPTIONS','HEAD'].map(m => <option key={m}>{m}</option>)}
      </select></label>
      <label><span>Path</span><input name="path" required defaultValue={s?.match_path ?? '*'} /></label>
      <label><span>HTTP status</span><input name="status" type="number" min="200" max="599" required defaultValue={s?.status_code ?? 200} /></label>
      <label><span>Delay (ms)</span><input name="delay" type="number" min="0" max="120000" required defaultValue={s?.delay_ms ?? 0} /></label>
      <label><span>Jitter (ms)</span><input name="jitter" type="number" min="0" max="120000" required defaultValue={s?.jitter_ms ?? 0} /></label>
      <label><span>Fault</span><select name="fault" defaultValue={s?.fault_type ?? 'NONE'}>
        <option>NONE</option><option>TIMEOUT</option><option>CONNECTION_RESET</option><option>HTTP_ERROR</option>
      </select></label>
      <label className="body-field"><span>Description</span><input name="description" defaultValue={s?.description} /></label>
      <label className="half"><span>First response body · JSON</span>
        <textarea name="body" rows={12} required defaultValue={pretty(s ? s.response_body : {})} spellCheck={false} />
      </label>
      <label className="half"><span>Request rules, response headers and subsequent steps · JSON</span>
        <textarea name="rules" rows={12} required defaultValue={pretty(rules(s))} spellCheck={false} />
      </label>
      <div className="studio-actions">
        <span className="studio-message">{s ? 'Saving starts a fresh sequence for all sessions on this scenario.' : 'Choose the new scenario on its service card to activate it.'}</span>
        <button type="submit" className="primary-button">{s ? 'Save new version' : 'Create scenario'}</button>
      </div>
    </form>
  )
}

interface HistoryProps {
  current: Scenario
  restore: (version: number) => void
  reset: (session: string) => void
}

function HistoryPanel({ current, restore, reset }: HistoryProps) {
  const [history, setHistory] = useState<Scenario[]>([])
  const [error, setError] = useState('')
  const [version, setVersion] = useState(current.version)
  const [session, setSession] = useState('default')
  useEffect(() => {
    api.versions(current.id).then(setHistory).catch(e => setError(String(e)))
  }, [current.id])

  return (
    <div className="scenario-form history">
      <label><span>Version history</span>
        <select value={version} onChange={e => setVersion(Number(e.target.value))}>
          {history.map(s => <option key={s.version} value={s.version}>v{s.version} · {new Date(s.updated_at).toLocaleString()}</option>)}
        </select>
      </label>
      <button className="secondary-button" disabled={version >= current.version} onClick={() => restore(version)}>
        <History size={15} /> Restore as v{current.version + 1}
      </button>
      <label><span>Session ID</span><input value={session} onChange={e => setSession(e.target.value)} /></label>
      <button className="secondary-button" disabled={!/^[a-zA-Z0-9_.-]{1,64}$/.test(session)} onClick={() => reset(session)}>Reset session</button>
      <a className="body-field" href={api.wiremock(current.id, version)} download={`${current.key}-v${version}.json`}>
        <Download size={14} /> Download WireMock mappings for v{version}
      </a>
      {version !== current.version && <details className="body-field">
        <summary>Inspect v{version} before restoring</summary>
        <pre>{pretty(history.find(s => s.version === version))}</pre>
      </details>}
      {error && <p role="alert">{error}</p>}
    </div>
  )
}
