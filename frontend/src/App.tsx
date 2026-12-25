import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import type { TripRequest } from './api/client'
import { CheckpointTable } from './components/CheckpointTable'
import { RouteCard } from './components/RouteCard'
import { TimeLog } from './components/TimeLog'
import { TripForm } from './components/TripForm'
import { HOUR_MS, LETTERS } from './format'
import { hasForecast, LAST_HOUR, type Cause } from './heatmap'
import { useTrip, type Plan } from './useTrip'

// The map library is big. Loading it on its own lets the form appear first.
const RouteMap = lazy(() => import('./components/RouteMap'))

export default function App() {
  const { plan, loading, error, start } = useTrip()
  const [selected, setSelected] = useState(0) // the route whose checkpoints are shown
  const [open, setOpen] = useState<number | null>(null) // the checkpoint with details
  const [hour, setHour] = useState(0) // the slider, in hours after departure
  const [cause, setCause] = useState<Cause>('all')
  const mapColumn = useRef<HTMLElement>(null)
  const trip = plan?.trip

  const handleSubmit = useCallback(
    (request: TripRequest) => {
      setSelected(0)
      setOpen(null)
      setHour(0)
      start(request)
    },
    [start],
  )

  const handleSelect = useCallback((route: number) => {
    setSelected(route)
    setOpen(null)
  }, [])

  // Opening a checkpoint also moves the slider to its arrival time, so the heatmap shows
  // the same weather that the truck meets there.
  const handleOpen = useCallback(
    (checkpoint: number | null, route = selected) => {
      setOpen(checkpoint)
      if (checkpoint === null || !trip) return
      setSelected(route)
      const eta = Date.parse(trip.routes[route].checkpoints[checkpoint].eta)
      setHour(Math.min((eta - Date.parse(trip.departure)) / HOUR_MS, LAST_HOUR))
    },
    [trip, selected],
  )

  // On a phone the map can be out of view when there is something new on it.
  useEffect(() => {
    if (trip) mapColumn.current?.scrollIntoView()
  }, [trip, open])

  return (
    <div className="app">
      <header>
        <TripForm loading={loading} onSubmit={handleSubmit} />
        {error && (
          <p role="alert" className="notice" data-kind="error">
            {error}
          </p>
        )}
      </header>

      <main ref={mapColumn}>
        <Suspense fallback={<p role="status">Loading the map…</p>}>
          <RouteMap
            plan={plan}
            selected={selected}
            open={open}
            hour={hour}
            cause={cause}
            onSelect={handleSelect}
            onOpen={handleOpen}
          />
        </Suspense>
        {plan && (
          <TimeLog
            trip={plan.trip}
            selected={selected}
            hour={hour}
            cause={cause}
            message={heatmapMessage(plan, hour)}
            onHour={setHour}
            onCause={setCause}
          />
        )}
      </main>

      <div className="results">
        {trip && (
          <>
            {trip.notices.map(({ kind, text }) => (
              <p key={kind} role="alert" className="notice" data-kind={kind}>
                {text}
              </p>
            ))}
            {trip.routes.map((route, index) => (
              <RouteCard
                key={index}
                route={route}
                letter={LETTERS[index]}
                index={index}
                selected={index === selected}
                onSelect={handleSelect}
              />
            ))}
            <section>
              <h2>Checkpoints on route {LETTERS[selected]}</h2>
              <p>
                Arrival times assume driving without a stop. After 11 hours of driving, US rules
                require 10 hours off, so plan extra time for longer trips.
              </p>
              <CheckpointTable
                checkpoints={trip.routes[selected].checkpoints}
                open={open}
                onOpen={handleOpen}
              />
            </section>
          </>
        )}
        <footer>
          <p>This is a demo. Check official road and weather reports before you drive.</p>
          <p>
            {trip && <>{trip.credit}. </>}
            Weather by <a href="https://open-meteo.com">Open-Meteo</a>. Place search by{' '}
            <a href="https://photon.komoot.io">Photon</a>. Map data ©{' '}
            <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors.{' '}
            <a href="https://www.openstreetmap.org/fixthemap">Report a map mistake</a>
          </p>
        </footer>
      </div>
    </div>
  )
}

/** What the driver should know about the heatmap at this hour. */
function heatmapMessage({ weather, weatherError }: Plan, hour: number) {
  if (weatherError) return weatherError
  if (!weather) return 'Loading the heatmap…'
  if (!hasForecast(weather, hour)) return 'The forecast ends before this hour.'
  return 'The heatmap blends nearby forecasts. Checkpoints set the risk.'
}
