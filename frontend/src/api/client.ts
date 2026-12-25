// Every call to the Django backend goes through this file.

const UNREACHABLE = 'Could not reach the server. Please try again in a moment.'

export interface Place {
  label: string
  county: string // empty when it isn't known
  lat: number
  lon: number
}

/** Suggests US places that match the text typed so far. */
export function searchPlaces(text: string, signal: AbortSignal) {
  return getJson<Place[]>(`/places/?q=${encodeURIComponent(text)}`, signal)
}

async function getJson<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(`/api${path}`, { signal }).catch(() => {
    throw new Error(UNREACHABLE)
  })
  if (!response.ok) {
    // Django explains a problem in "detail". Without one, Django never answered.
    const body = await response.json().catch(() => null)
    throw new Error(body?.detail ?? UNREACHABLE)
  }
  return response.json() as Promise<T>
}
