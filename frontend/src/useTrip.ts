import { useCallback, useRef, useState } from 'react'
import { loadCorridorWeather, planTrip } from './api/client'
import type { CorridorWeather, Trip, TripRequest } from './api/client'

export interface Plan {
  request: TripRequest
  trip: Trip
  weather: CorridorWeather | null // null until the heatmap has loaded
  weatherError: string
}

/** Plans a trip in two steps: first the routes, then the weather for the heatmap. */
export function useTrip() {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const latest = useRef(new AbortController())

  const start = useCallback(async (request: TripRequest) => {
    latest.current.abort() // a newer trip replaces one that is still loading
    const { signal } = (latest.current = new AbortController())
    setLoading(true)
    setError('')
    setPlan(null)
    try {
      const trip = await planTrip(request, signal)
      setPlan({ request, trip, weather: null, weatherError: '' })
      setLoading(false)
      // The routes are on the screen already. A problem from here on only hides the heatmap.
      const loaded = await loadCorridorWeather(trip, signal).then(
        (weather) => ({ weather }),
        (problem: Error) => ({ weatherError: problem.message }),
      )
      if (!signal.aborted) setPlan({ request, trip, weather: null, weatherError: '', ...loaded })
    } catch (problem) {
      if (signal.aborted) return
      setError((problem as Error).message)
      setLoading(false)
    }
  }, [])

  return { plan, loading, error, start }
}
