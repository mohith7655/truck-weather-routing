import { memo, useId, useState, type FormEvent } from 'react'
import type { Place, TripRequest } from '../api/client'
import { PlaceInput } from './PlaceInput'
import styles from './TripForm.module.css'

const INTERVALS = [10, 25, 50]

interface TripFormProps {
  loading: boolean
  onSubmit: (request: TripRequest) => void
}

/** The form for one trip. The browser checks the fields before the form is sent. */
export const TripForm = memo(function TripForm({ loading, onSubmit }: TripFormProps) {
  const id = useId()
  const [origin, setOrigin] = useState<Place | null>(null)
  const [destination, setDestination] = useState<Place | null>(null)
  const [departure, setDeparture] = useState(tomorrowMorning)
  const [load, setLoad] = useState('40000')
  const [interval, setInterval] = useState(25)

  function handleSubmit(event: FormEvent) {
    event.preventDefault() // stops the browser from loading a new page
    if (!origin || !destination) return
    onSubmit({ origin, destination, departure, load_lb: Number(load), interval_miles: interval })
  }

  return (
    <form className={styles.sign} onSubmit={handleSubmit}>
      <h1>Weather-Aware Truck Routing</h1>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} />
      <div className={styles.field}>
        <label htmlFor={`${id}-departure`}>
          Departure <small>local time at the origin</small>
        </label>
        <input
          id={`${id}-departure`}
          type="datetime-local"
          required
          value={departure}
          onChange={(event) => setDeparture(event.target.value)}
        />
      </div>
      <div className={styles.pair}>
        <div className={styles.field}>
          <label htmlFor={`${id}-load`}>
            Load weight <small>lb</small>
          </label>
          <input
            id={`${id}-load`}
            type="number"
            inputMode="numeric"
            required
            min={0}
            max={80000}
            value={load}
            onChange={(event) => setLoad(event.target.value)}
          />
        </div>
        <fieldset className={styles.field}>
          <legend>
            Checkpoint every <small>miles</small>
          </legend>
          <div className={styles.choices}>
            {INTERVALS.map((miles) => (
              <label key={miles}>
                <input
                  type="radio"
                  name="interval"
                  checked={interval === miles}
                  onChange={() => setInterval(miles)}
                />
                {miles}
              </label>
            ))}
          </div>
        </fieldset>
      </div>
      <button type="submit" disabled={loading}>
        {loading ? 'Checking roads and weather…' : 'Compare routes'}
      </button>
      {loading && <p className={styles.patience}>Long trips can take up to 20 seconds.</p>}
    </form>
  )
})

/** Tomorrow at 8 AM, in the format that the date field uses. */
function tomorrowMorning() {
  const date = new Date()
  date.setDate(date.getDate() + 1)
  const [month, day] = [date.getMonth() + 1, date.getDate()].map((n) => `${n}`.padStart(2, '0'))
  return `${date.getFullYear()}-${month}-${day}T08:00`
}
