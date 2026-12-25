import { useState } from 'react'
import type { Place } from './api/client'
import { PlaceInput } from './components/PlaceInput'

export default function App() {
  const [origin, setOrigin] = useState<Place | null>(null)
  const [destination, setDestination] = useState<Place | null>(null)

  return (
    <main className="page">
      <h1>Weather-Aware Truck Routing</h1>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} />
      {origin && destination && (
        <p>
          From {origin.label} ({origin.lat}, {origin.lon}) to {destination.label} (
          {destination.lat}, {destination.lon}).
        </p>
      )}
      <footer>
        Place search by <a href="https://photon.komoot.io">Photon</a>, using data ©{' '}
        <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors.
      </footer>
    </main>
  )
}
