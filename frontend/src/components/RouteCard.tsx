import { memo } from 'react'
import type { Route } from '../api/client'
import { clockTime, duration, oneDecimal } from '../format'
import { bestTitle, RISK_LEVELS } from '../risk'
import { RiskMark } from './RiskMark'
import styles from './RouteCard.module.css'

interface RouteCardProps {
  route: Route
  letter: string
  index: number
  selected: boolean
  onSelect: (index: number) => void
}

/** The summary of one route. Clicking it shows that route's checkpoints. */
export const RouteCard = memo(function RouteCard(props: RouteCardProps) {
  const { route, letter, index, selected, onSelect } = props
  const arrival = route.checkpoints.at(-1)!

  return (
    <article className={`${styles.card} ${route.recommended ? styles.recommended : ''}`}>
      {route.recommended && <p className={styles.band}>{bestTitle(route)}</p>}
      <h2>
        <button type="button" aria-pressed={selected} onClick={() => onSelect(index)}>
          <span className="letter" data-selected={selected}>
            {letter}
          </span>
          {route.roads.join(', ') || 'Local roads'}
        </button>
      </h2>
      <dl className={styles.facts}>
        <div>
          <dt>Distance</dt>
          <dd>{oneDecimal(route.miles)} mi</dd>
        </div>
        <div>
          <dt>Driving time</dt>
          <dd>{duration(route.minutes)}</dd>
        </div>
        <div>
          <dt>Arrival</dt>
          <dd>{clockTime(arrival.eta, arrival.time_zone)}</dd>
        </div>
      </dl>
      <p>{route.reason}</p>
      <ul className={styles.levels} aria-label="Miles at each risk level">
        {RISK_LEVELS.map(({ id }) => (
          <li key={id} data-empty={route.miles_by_risk[id] === 0}>
            <strong>{oneDecimal(route.miles_by_risk[id])}</strong>
            <RiskMark risk={id} withLabel />
          </li>
        ))}
      </ul>
      {/* An average over only a part of the road would look better than it is. */}
      {route.average_risk !== null && route.miles_without_forecast === 0 && (
        <p className={styles.average}>
          Average risk {route.average_risk.toFixed(2)}, from 0 (Low) to 4 (No Travel).
        </p>
      )}
    </article>
  )
})
