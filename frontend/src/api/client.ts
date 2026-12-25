// Every call to the Django backend goes through this file.

const UNREACHABLE = 'Could not reach the server. Please try again in a moment.'
const TOO_MANY = 'That was a lot of requests in a short time. Please try again in a minute.'

export interface Place {
  label: string
  county: string // empty when it isn't known
  lat: number
  lon: number
}

export interface TripRequest {
  origin: Place
  destination: Place
  departure: string // the local time at the origin, such as 2026-12-26T08:00
  load_lb: number
  interval_miles: number
}

export type Risk = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'

export interface Checkpoint {
  mile: number
  lat: number
  lon: number
  eta: string
  time_zone: string
  weather: { wind_mph: number; gust_mph: number; rain_in_hr: number; snow_in_hr: number } | null
  risk: Risk | null // null when there is no forecast
  causes: Record<'wind' | 'rain' | 'snow' | 'load', Risk> | null
  line: [number, number][] // the road this checkpoint speaks for, as [longitude, latitude]
}

export interface Route {
  roads: string[]
  miles: number
  minutes: number
  miles_by_risk: Record<Risk, number>
  miles_without_forecast: number
  average_risk: number | null
  recommended: boolean
  reason: string
  checkpoints: Checkpoint[]
}

export interface Grid {
  spacing: number // in degrees
  points: { lat: number; lon: number }[]
}

export interface Trip {
  departure: string
  routes: Route[] // the best one first
  notices: { kind: 'no_forecast' | 'no_travel' | 'fewer_routes'; text: string }[]
  grid: Grid
  credit: string
}

/** For each grid point, one value for every hour after departure. Null means no forecast. */
export interface CorridorWeather {
  wind_mph: (number | null)[][]
  rain_in_hr: (number | null)[][]
  snow_in_hr: (number | null)[][]
}

/** Suggests US places that match the text typed so far. */
export function searchPlaces(text: string, signal: AbortSignal) {
  return ask<Place[]>(`/places/?q=${encodeURIComponent(text)}`, { signal })
}

/** Compares three truck routes and recommends the safest. */
export function planTrip(request: TripRequest, signal: AbortSignal) {
  return ask<Trip>('/trip/', { signal, ...jsonBody(request) })
}

/** Loads all 49 hours of weather around the routes at once. */
export function loadCorridorWeather(trip: Trip, signal: AbortSignal) {
  const request = { points: trip.grid.points, start: trip.departure }
  return ask<CorridorWeather>('/heatmap/', { signal, ...jsonBody(request) })
}

function jsonBody(data: unknown): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }
}

async function ask<T>(path: string, options: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, options).catch(() => {
    throw new Error(UNREACHABLE)
  })
  if (response.status === 429) throw new Error(TOO_MANY)
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw new Error(firstMessage(problem) ?? UNREACHABLE)
  }
  return response.json() as Promise<T>
}

/** Django explains a problem as { detail: "…" } or as { load_lb: ["…"] }. */
function firstMessage(problem: unknown): string | null {
  if (typeof problem === 'string') return problem
  if (typeof problem !== 'object' || problem === null) return null
  return firstMessage(Object.values(problem)[0])
}
