import type { Risk } from '../api/client'
import { riskLevel } from '../risk'

/** The small shape that stands for a risk level. The name is there for screen readers. */
export function RiskMark({ risk, withLabel = false }: { risk: Risk | null; withLabel?: boolean }) {
  const { label, color, shape } = riskLevel(risk)
  return (
    <span className="risk-mark">
      <svg viewBox="0 0 20 20" role="img" aria-label={label} aria-hidden={withLabel}>
        <path d={shape} fill={color} />
      </svg>
      {withLabel && label}
    </span>
  )
}
