import { ArrowRight, Boxes, Network, Server } from 'lucide-react'

export function Architecture() {
  return (
    <section className="panel architecture-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Request path</p>
          <h2>Runtime routing architecture</h2>
        </div>
      </div>
      <div className="architecture-flow">
        <div className="arch-node"><Boxes size={22} /><strong>Application</strong><span>Calls stable virtual URL</span></div>
        <ArrowRight className="arch-arrow" />
        <div className="arch-node emphasized"><Network size={22} /><strong>Service Proxy</strong><span>Resolves mode + scenario</span></div>
        <ArrowRight className="arch-arrow" />
        <div className="arch-split">
          <div className="arch-node"><Server size={22} /><strong>Real Service</strong><span>Pass-through</span></div>
          <div className="or">OR</div>
          <div className="arch-node"><Server size={22} /><strong>Mock / Fault</strong><span>Deterministic response</span></div>
        </div>
      </div>
    </section>
  )
}
