import type { ServiceMode } from '../types'

export function ModeBadge({ mode }: { mode: ServiceMode }) {
  return <span className={`mode-badge mode-${mode.toLowerCase()}`}>{mode}</span>
}
