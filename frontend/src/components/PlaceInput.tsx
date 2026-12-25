import { useId, useState, type KeyboardEvent } from 'react'
import type { Place } from '../api/client'
import { usePlaceSearch, type PlaceSearch } from './usePlaceSearch'
import styles from './PlaceInput.module.css'

const PICK_A_PLACE = 'Pick a place from the list.'

interface PlaceInputProps {
  label: string
  value: Place | null
  onChange: (place: Place | null) => void
}

/**
 * A text box that suggests places. The user has to pick a suggestion, because
 * typed text alone doesn't tell us where the place is.
 */
export function PlaceInput({ label, value, onChange }: PlaceInputProps) {
  const id = useId()
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)

  // Once a place is picked, there is nothing left to search for.
  const search = usePlaceSearch(value ? '' : text)
  const places = search.status === 'found' ? search.places : []
  const message = messageFor(search)
  const showPlaces = open && places.length > 0

  function handleTyping(newText: string) {
    setText(newText)
    setOpen(true)
    setActive(0)
    if (value) onChange(null) // the earlier choice no longer matches the text
  }

  function pick(place: Place) {
    setText(place.label)
    setOpen(false)
    onChange(place)
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === 'Escape') setOpen(false)
    if (event.key === 'ArrowDown') setOpen(true) // brings back a list that Escape closed
    if (!showPlaces) return

    if (event.key === 'ArrowDown') setActive((active + 1) % places.length)
    else if (event.key === 'ArrowUp') setActive((active - 1 + places.length) % places.length)
    else if (event.key === 'Enter') pick(places[active])
    else return
    event.preventDefault() // these keys now belong to the list, not the text box
  }

  return (
    <div className={styles.field}>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        // The browser shows this message when the form is sent without a picked place.
        ref={(input) => input?.setCustomValidity(value ? '' : PICK_A_PLACE)}
        type="text"
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        placeholder="City, address or ZIP code"
        value={text}
        aria-autocomplete="list"
        aria-expanded={showPlaces}
        aria-controls={showPlaces ? `${id}-list` : undefined}
        aria-activedescendant={showPlaces ? `${id}-${active}` : undefined}
        onChange={(event) => handleTyping(event.target.value)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={handleKeyDown}
      />

      {showPlaces && (
        // Without preventDefault, pressing the mouse would close the list before the click.
        <ul
          id={`${id}-list`}
          role="listbox"
          aria-label={label}
          className={styles.panel}
          onMouseDown={(event) => event.preventDefault()}
        >
          {places.map((place, index) => (
            <li
              key={`${place.label} ${place.county}`}
              id={`${id}-${index}`}
              role="option"
              aria-selected={index === active}
              onMouseEnter={() => setActive(index)}
              onClick={() => pick(place)}
            >
              {place.label}
              {place.county && <small>County: {place.county}</small>}
            </li>
          ))}
        </ul>
      )}
      {open && message && (
        <p role="status" className={`${styles.panel} ${styles.message}`}>
          {message}
        </p>
      )}
      {!open && text && !value && <p className={styles.hint}>{PICK_A_PLACE}</p>}
    </div>
  )
}

function messageFor(search: PlaceSearch) {
  if (search.status === 'searching') return 'Searching…'
  if (search.status === 'failed') return search.message
  if (search.status === 'found' && search.places.length === 0) {
    return 'No US place matches that. Try a city, an address or a ZIP code.'
  }
  return null
}
