import { memo } from 'react'
import type { Risk, Route, Trip } from '../api/client'
import { clockTime, duration, HOUR_MS, LETTERS, oneDecimal } from '../format'
import { LAST_HOUR, type Cause } from '../heatmap'
import { RISK_LEVELS, RISK_STARTS, riskLevel } from '../risk'
import { truckAt } from '../truck'
import { RiskMark } from './RiskMark'
import styles from './TimeLog.module.css'

const TICKS = [0, 6, 12, 18, 24, 30, 36, 42, 48]
const CAUSES: { id: Cause; label: string }[] = [
  { id: 'all', label: 'All risks' },
  { id: 'wind', label: 'Wind' },
  { id: 'rain', label: 'Rain' },
  { id: 'snow', label: 'Snow' },
]

interface TimeLogProps {
  trip: Trip
  selected: number
  hour: number
  cause: Cause
  message: string // about the heatmap, such as "Loading…"
  onHour: (hour: number) => void
  onCause: (cause: Cause) => void
}

/**
 * The 48-hour slider, drawn like a driver's log: one bar for each route, colored by the
 * risk at that hour. Moving it only changes "hour" on this page. Nothing is downloaded.
 */
export function TimeLog(props: TimeLogProps) {
  const { trip, selected, hour, cause, message, onHour, onCause } = props
  const time = Date.parse(trip.departure) + hour * HOUR_MS
  const truck = truckAt(trip.routes[selected], time)
  const clock = clockTime(time, truck.timeZone, {
    weekday: 'long',
    month: 'short',
    day: 'numeric',
    timeZoneName: 'short',
  })

  return (
    <section className={styles.log} aria-label="Weather over the next 48 hours">
      <div className={styles.top}>
        <p className={styles.clock}>
          <strong>{clock}</strong>
          <span>
            {hour === 0 ? 'At departure' : `${duration(hour * 60)} after departure`}. Truck{' '}
            {LETTERS[selected]} {truck.arrived ? 'has arrived' : `is at mile ${Math.round(truck.mile)}`}.
          </span>
        </p>
        <fieldset className={styles.causes}>
          <legend>Heatmap</legend>
          {CAUSES.map(({ id, label }) => (
            <label key={id}>
              <input type="radio" name="cause" checked={cause === id} onChange={() => onCause(id)} />
              {label}
            </label>
          ))}
        </fieldset>
      </div>

      <div className={styles.chart}>
        <Lanes trip={trip} selected={selected} />
        <input
          type="range"
          min={0}
          max={LAST_HOUR}
          step={0.05}
          value={hour}
          aria-label="Hours after departure"
          aria-valuetext={clock}
          onChange={(event) => onHour(Number(event.target.value))}
          onKeyDown={(event) => {
            // The arrow keys move half an hour. The step alone would be only 3 minutes.
            const direction = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[event.key]
            if (!direction) return
            event.preventDefault()
            onHour(Math.min(Math.max(hour + direction / 2, 0), LAST_HOUR))
          }}
        />
        <div className={styles.now} style={{ left: `${(hour / LAST_HOUR) * 100}%` }} />
      </div>

      <div className={styles.bottom}>
        <Legend cause={cause} withNoForecast={trip.notices[0]?.kind === 'no_forecast'} />
        <p role="status">{message}</p>
      </div>
    </section>
  )
}

/** The colored bars and the hour marks. They stay the same while the slider moves. */
const Lanes = memo(function Lanes({ trip, selected }: { trip: Trip; selected: number }) {
  return (
    <>
      {trip.routes.map((route, index) => (
        <div key={index} className={styles.lane} data-selected={index === selected}>
          <span className={styles.letter}>{LETTERS[index]}</span>
          {stretches(route, trip.departure).map(({ risk, start, end }) => (
            <span
              key={start}
              className={styles.stretch}
              title={`${riskLevel(risk).label}, hour ${oneDecimal(start)} to ${oneDecimal(end)}`}
              style={{
                left: `${(start / LAST_HOUR) * 100}%`,
                width: `${((end - start) / LAST_HOUR) * 100}%`,
                background: riskLevel(risk).color,
              }}
            />
          ))}
        </div>
      ))}
      <ol className={styles.ticks} aria-hidden>
        {TICKS.map((tick) => (
          <li key={tick} style={{ left: `${(tick / LAST_HOUR) * 100}%` }}>
            {tick}
          </li>
        ))}
      </ol>
    </>
  )
})

/** Explains the colors. For wind, rain or snow alone, it also shows where each one starts. */
function Legend({ cause, withNoForecast }: { cause: Cause; withNoForecast: boolean }) {
  return (
    <ul className={styles.legend} aria-label="Risk levels">
      {RISK_LEVELS.map(({ id }, level) => (
        <li key={id}>
          <RiskMark risk={id} withLabel />
          {cause !== 'all' && (
            <small>
              {level === 0
                ? `under ${RISK_STARTS[cause].starts[1]}`
                : `from ${RISK_STARTS[cause].starts[level]}`}{' '}
              {RISK_STARTS[cause].unit}
            </small>
          )}
        </li>
      ))}
      {withNoForecast && (
        <li>
          <RiskMark risk={null} withLabel />
        </li>
      )}
    </ul>
  )
}

/** Splits a drive into stretches with the same risk, measured in hours after departure. */
function stretches(route: Route, departure: string) {
  const found: { risk: Risk | null; start: number; end: number }[] = []
  const hours = route.checkpoints.map((c) => (Date.parse(c.eta) - Date.parse(departure)) / HOUR_MS)
  route.checkpoints.forEach(({ risk }, i) => {
    // Each checkpoint speaks for the road halfway to the next one.
    const halfway = i + 1 < hours.length ? (hours[i] + hours[i + 1]) / 2 : hours[i]
    const last = found.at(-1)
    const start = last?.end ?? 0
    const end = Math.min(halfway, LAST_HOUR)
    if (last?.risk === risk) last.end = end
    else if (end > start) found.push({ risk, start, end })
  })
  return found
}
