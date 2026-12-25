import { useCallback, useRef, useState } from 'react'
import { loadCorridorWeather, planTrip } from './api/client'
import type { CorridorWeather, Trip, TripRequest } from './api/client'

export interface Plan {
  request: TripRequest
  trip: Trip
  weather: CorridorWeather | null // null until the heatmap has loaded
  weatherError: string
}

const MINUTE_MS = 60 * 1000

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
      const show = (weather: CorridorWeather | null, weatherError = '') => {
        if (!signal.aborted) setPlan({ request, trip, weather, weatherError })
      }
      setLoading(false)
      // The routes are on the screen now. A problem from here on only delays the heatmap. The
      // free weather service has a limit for each minute, so a second try a bit later helps.
      for (let triesLeft = 2; !signal.aborted; triesLeft--) {
        show(null)
        try {
          return show(await loadCorridorWeather(trip, signal))
        } catch (problem) {
          const reason = (problem as Error).message
          if (triesLeft === 0) return show(null, `The heatmap could not be loaded. ${reason}`)
          show(null, 'The heatmap could not be loaded yet. The page tries again in a minute.')
          await new Promise((resolve) => setTimeout(resolve, MINUTE_MS))
        }
      }
    } catch (problem) {
      if (signal.aborted) return
      setError((problem as Error).message)
      setLoading(false)
    }
  }, [])

  return { plan, loading, error, start }
}
