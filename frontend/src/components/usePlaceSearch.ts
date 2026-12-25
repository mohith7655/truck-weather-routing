import { useEffect, useState } from 'react'
import { searchPlaces, type Place } from '../api/client'

const MIN_LETTERS = 3
const TYPING_PAUSE_MS = 300

type Result = { status: 'found'; places: Place[] } | { status: 'failed'; message: string }

export type PlaceSearch = Result | { status: 'idle' } | { status: 'searching' }

/** Searches for places as the user types, each time they pause for a moment. */
export function usePlaceSearch(text: string): PlaceSearch {
  const query = text.trim()
  const [latest, setLatest] = useState<{ query: string; result: Result } | null>(null)

  useEffect(() => {
    if (query.length < MIN_LETTERS) return

    const request = new AbortController()
    const timer = setTimeout(() => {
      searchPlaces(query, request.signal).then(
        (places) => setLatest({ query, result: { status: 'found', places } }),
        (error: Error) => {
          if (request.signal.aborted) return
          setLatest({ query, result: { status: 'failed', message: error.message } })
        },
      )
    }, TYPING_PAUSE_MS)

    // React runs this when the text changes again. It cancels the older search,
    // so a slow answer for "dal" can never replace the answer for "dallas".
    return () => {
      clearTimeout(timer)
      request.abort()
    }
  }, [query])

  if (query.length < MIN_LETTERS) return { status: 'idle' }
  // An answer for older text doesn't count: the current search is still running.
  return latest?.query === query ? latest.result : { status: 'searching' }
}
