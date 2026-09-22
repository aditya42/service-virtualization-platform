import { Activity, Cable, CircleDot, RefreshCw, ShieldCheck } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api } from './api/client'
import { Architecture } from './components/Architecture'
import { AuditTable } from './components/AuditTable'
import { ServiceCard } from './components/ServiceCard'
import { ScenarioStudio } from './components/ScenarioStudio'
import type { AuditEvent, ServiceDependency } from './types'
import './styles.css'

export default function App() {
  const [services, setServices] = useState<ServiceDependency[]>([])
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [serviceData, auditData] = await Promise.all([api.services(), api.audit()])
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
    void api.audit().then(setEvents)
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-mark"><Cable size={20} /></div>
        <div>
          <strong>Service Virtualization</strong>
          <span>Developer Quality Platform</span>
        </div>
        <div className="topbar-right">
          <span className="health"><span className="health-dot" /> Platform online</span>
          <button type="button" className="secondary-button" onClick={() => void load()}><RefreshCw size={15} /> Refresh</button>
        </div>
      </header>

      <main>
        <section className="hero">
          <div>
            <p className="eyebrow">Dependency control plane</p>
            <h1>Keep development moving when downstream services are not ready.</h1>
            <p className="hero-copy">Route each dependency to a real upstream, a deterministic mock scenario, or an injected failure without changing application code.</p>
          </div>
          <div className="command-card">
            <span>Example developer workflow</span>
            <code>$ mock payment decline</code>
            <code>$ mock inventory out-of-stock</code>
            <code>$ mock payment timeout</code>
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
          {services.map((service) => <ServiceCard key={service.id} service={service} onUpdated={updateService} />)}
        </section>

        <ScenarioStudio services={services} onCreated={() => void load()} />
        <Architecture />
        <AuditTable events={events} />
      </main>
    </div>
  )
}
