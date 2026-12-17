import { Activity, Cable, CircleDot, RefreshCw, ShieldCheck } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api } from './api/client'
import { Architecture } from './components/Architecture'
import { AuditTable } from './components/AuditTable'
import { ServiceCard } from './components/ServiceCard'
import { ScenarioStudio } from './components/ScenarioStudio'
import type { AuditEvent, ContractReport, Scenario, ServiceDependency } from './types'
import './styles.css'

export default function App() {
  const [services, setServices] = useState<ServiceDependency[]>([])
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [contracts, setContracts] = useState<ContractReport>()
  const [selection, select] = useState<{ serviceId: number, scenarioId: number }>()
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [serviceData, auditData, report] = await Promise.all([api.services(), api.audit(), api.check()])
      const groups = await Promise.all(serviceData.map(s => api.scenarios(s.id)))
      setScenarios(groups.flat())
      setContracts(report)
      setServices(serviceData)
      setEvents(auditData)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load platform data')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void load() }, [])

  const metrics = useMemo(() => ({
    total: services.length,
    mocked: services.filter((s) => s.mode === 'MOCK').length,
    real: services.filter((s) => s.mode === 'REAL').length,
    faults: services.filter((s) => s.mode === 'FAULT').length,
  }), [services])

  function updateService(updated: ServiceDependency) {
    setServices((current) => current.map((service) => service.id === updated.id ? updated : service))
    void api.audit().then(setEvents).catch(err => setError(String(err)))
  }

  function edit(serviceId: number, scenarioId: number) {
    select({serviceId, scenarioId})
    document.getElementById('studio')?.scrollIntoView({block: 'start'})
  }

  const unbound = contracts?.scenarios.filter(s => s.status === 'unbound').length ?? 0
  const failures = contracts?.scenarios.filter(s => s.status === 'failed') ?? []

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-mark"><Cable size={20} /></div>
        <div>
          <strong>Service Virtualization</strong>
          <span>Developer Quality Platform</span>
        </div>
        <div className="topbar-right">
          {!error && <span className="health"><span className="health-dot" />{loading ? "Refreshing…" : "Platform online"}</span>}
          <button type="button" className="secondary-button" onClick={() => void load()}><RefreshCw size={15} /> Refresh</button>
        </div>
      </header>

      <main>
        <section className="hero">
          <div>
            <p className="eyebrow">Service virtualization</p>
            <h1>Dependency control</h1>
            <p className="hero-copy">Choose how each dependency responds. Use the scenario editor to change latency, model a retry or replay a saved version.</p>
          </div>
          <div className="command-card">
            <span>Contract checks</span>
            <strong className={failures.length ? 'warning' : 'success'}>
              {contracts ? `${contracts.checked - failures.length} of ${contracts.checked} passing` : 'Awaiting results'}
            </strong>
            {contracts && <p>{unbound ? `${unbound} scenarios without a contract` : 'All scenarios have a contract'}</p>}
            {failures.map(s => <p key={s.service+'/'+s.key} className="warning">{s.service}/{s.key} · {s.errors.join(' · ')}</p>)}
          </div>
        </section>

        {error && <div className="error-banner">{error}</div>}

        <section className="metric-grid">
          <div className="metric-card"><CircleDot size={18} /><div><strong>{metrics.total}</strong><span>Dependencies</span></div></div>
          <div className="metric-card"><ShieldCheck size={18} /><div><strong>{metrics.mocked}</strong><span>Mocked</span></div></div>
          <div className="metric-card"><Cable size={18} /><div><strong>{metrics.real}</strong><span>Real upstream</span></div></div>
          <div className="metric-card"><Activity size={18} /><div><strong>{metrics.faults}</strong><span>Fault injection</span></div></div>
        </section>

        <section className="section-heading">
          <div><p className="eyebrow">Dependency catalog</p><h2>Virtualized services</h2></div>
          <span>{loading ? 'Loading…' : `${services.length} services configured`}</span>
        </section>

        <section className="service-grid">
          {services.map((service) => <ServiceCard key={service.id} service={service} scenarios={scenarios.filter(s => s.service_id === service.id)} onEdit={edit} onUpdated={updateService} />)}
        </section>

        <ScenarioStudio key={selection ? selection.serviceId + '-' + selection.scenarioId : 'initial'} services={services} scenarios={scenarios} selection={selection}
          onSelect={(serviceId, scenarioId) => select({serviceId, scenarioId})}
          onSaved={async (saved) => {
            await load()
            if (saved) select({serviceId: saved.service_id, scenarioId: saved.id})
          }} />
        <Architecture />
        <AuditTable events={events} />
      </main>
    </div>
  )
}
