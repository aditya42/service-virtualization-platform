import type { AuditEvent } from '../types'

export function AuditTable({ events }: { events: AuditEvent[] }) {
  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Traceability</p>
          <h2>Recent activity</h2>
        </div>
        <span className="subtle">Last {events.length} events</span>
      </div>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Time</th><th>Service</th><th>Action</th><th>Details</th></tr></thead>
          <tbody>
            {events.length === 0 && <tr><td colSpan={4} className="empty-cell">No events yet.</td></tr>}
            {events.map((event) => (
              <tr key={event.id}>
                <td>{new Date(event.created_at).toLocaleString()}</td>
                <td><code>{event.service_key}</code></td>
                <td>{event.action}</td>
                <td><code>{JSON.stringify(event.details)}</code></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
