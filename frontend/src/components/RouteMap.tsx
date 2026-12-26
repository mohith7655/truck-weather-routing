import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Map as MapView, Marker, NavigationControl, Popup, setWorkerUrl } from 'maplibre-gl'
import type { CanvasSource, GeoJSONSource, MapMouseEvent } from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import 'maplibre-gl/dist/maplibre-gl.css'
import { duration, HOUR_MS, LETTERS, oneDecimal } from '../format'
import { createHeatmap, type Cause } from '../heatmap'
import { placeLabels } from '../labels'
import { addLayers, checkpointData, labelData, roadData, tripCamera } from '../mapLayers'
import { bestTitle } from '../risk'
import { truckAt } from '../truck'
import type { Plan } from '../useTrip'
import { CheckpointDetails } from './CheckpointDetails'
import styles from './RouteMap.module.css'

setWorkerUrl(workerUrl) // MapLibre prepares its map tiles in a background thread

const MAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'
const LOWER_48: [number, number, number, number] = [-125, 24.5, -66.5, 49.5]

interface RouteMapProps {
  plan: Plan | null
  selected: number
  open: number | null // the checkpoint with its details open
  hour: number
  cause: Cause
  onSelect: (route: number) => void
  onOpen: (checkpoint: number | null, route?: number) => void
}

/**
 * The map. MapLibre draws it outside of React, so each effect below copies one part of the
 * page's state to the map whenever that part changes.
 */
export default function RouteMap(props: RouteMapProps) {
  const { plan, selected, open, hour, cause, onSelect, onOpen } = props
  const box = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<MapView | null>(null) // set once the map is ready for data
  const [failed, setFailed] = useState(false)
  const [popupContent] = useState(() => document.createElement('div'))
  const trip = plan?.trip ?? null
  const checkpoint = open === null ? null : (trip?.routes[selected].checkpoints[open] ?? null)

  useEffect(() => {
    const newMap = new MapView({
      container: box.current!,
      style: MAP_STYLE,
      bounds: LOWER_48,
      dragRotate: false,
      // On a phone, one finger scrolls the page and two fingers move the map.
      cooperativeGestures: window.matchMedia('(pointer: coarse)').matches,
    })
    newMap.touchZoomRotate.disableRotation()
    newMap.addControl(new NavigationControl({ showCompass: false }))
    newMap.on('error', () => setFailed(!newMap.isStyleLoaded()))
    newMap.once('style.load', () => {
      addLayers(newMap)
      setFailed(false)
      setMap(newMap)
    })
    return () => newMap.remove()
  }, [])

  // The roads and checkpoints of a new trip
  useEffect(() => {
    if (!map) return
    map.getSource<GeoJSONSource>('roads')!.setData(roadData(trip))
    map.getSource<GeoJSONSource>('checkpoints')!.setData(checkpointData(trip))
    if (!trip) return
    map.resize() // the time log has just appeared below the map, which makes the map smaller
    map.flyTo({ ...tripCamera(map, trip), duration: 800 })
  }, [map, trip])

  // Icons and times for the selected route, small dots for the others
  useEffect(() => {
    map?.setFilter('checkpoints', ['==', ['get', 'route'], selected])
    map?.setFilter('times', ['==', ['get', 'route'], selected])
    map?.setFilter('other-checkpoints', ['!=', ['get', 'route'], selected])
  }, [map, selected])

  // A label on each route, with its letter, driving time and distance
  const labels = useRef<HTMLElement[]>([])
  useEffect(() => {
    if (!map || !trip) return
    const places = placeLabels(map, trip)
    map.getSource<GeoJSONSource>('labels')!.setData(labelData(places))
    const markers = trip.routes.map((route, index) => {
      const button = document.createElement('button')
      button.type = 'button'
      button.className = styles.label
      const title = route.recommended ? ` ${bestTitle(route)}` : ''
      // innerHTML is safe here, because these are only the app's own words and numbers.
      button.innerHTML =
        `${LETTERS[index]}<span>${title}</span>` +
        `<small> ${duration(route.minutes)}</small><small> ${oneDecimal(route.miles)} mi</small>`
      button.ariaLabel = `Show route ${button.textContent}`
      button.onclick = () => onSelect(index)
      const { position, anchor, offset } = places[index]
      return new Marker({ element: button, anchor, offset }).setLngLat(position).addTo(map)
    })
    labels.current = markers.map((marker) => marker.getElement())
    return () => markers.forEach((marker) => marker.remove())
  }, [map, trip, onSelect])
  useEffect(() => {
    labels.current.forEach((label, index) => (label.dataset.selected = String(index === selected)))
  }, [map, trip, selected])

  // The truck, at the place it reaches after this many hours
  useEffect(() => {
    if (!map || !trip) return void truck.remove()
    const time = Date.parse(trip.departure) + hour * HOUR_MS
    truck.setLngLat(truckAt(trip.routes[selected], time).position).addTo(map)
  }, [map, trip, selected, hour])

  // The heatmap: one picture that lies under the roads
  const heatmap = useMemo(() => {
    if (!plan?.weather) return null
    return createHeatmap(plan.trip, plan.weather, plan.request.load_lb)
  }, [plan])
  useEffect(() => {
    if (!map) return
    if (map.getSource('heatmap')) {
      map.removeLayer('heatmap')
      map.removeSource('heatmap')
    }
    if (!heatmap) return
    const { canvas, corners } = heatmap
    map.addSource('heatmap', { type: 'canvas', canvas, coordinates: corners, animate: false })
    const paint = { 'raster-fade-duration': 0 }
    map.addLayer({ id: 'heatmap', type: 'raster', source: 'heatmap', paint }, 'road-edges')
  }, [map, heatmap])
  useEffect(() => {
    if (!map || !heatmap) return
    heatmap.draw(hour, cause)
    const source = map.getSource<CanvasSource>('heatmap')!
    source.play() // play and pause together show the new picture once
    source.pause()
  }, [map, heatmap, hour, cause])

  // The details of one checkpoint
  useEffect(() => {
    if (!map || !checkpoint) return
    const options = { offset: 12, maxWidth: 'none', closeOnClick: false, focusAfterOpen: false }
    const popup = new Popup(options)
      .setLngLat([checkpoint.lon, checkpoint.lat])
      .setDOMContent(popupContent)
      .addTo(map)
    map.panBy(overflow(popup.getElement(), map.getContainer()))
    const close = () => onOpen(null)
    popup.on('close', close)
    return () => {
      popup.off('close', close)
      popup.remove()
    }
  }, [map, checkpoint, popupContent, onOpen])

  // Clicking a checkpoint opens it, clicking a road selects its route
  useEffect(() => {
    if (!map) return
    function find({ point: { x, y } }: MapMouseEvent) {
      const layers = ['checkpoints', 'times', 'other-checkpoints', 'roads']
      const near: [[number, number], [number, number]] = [
        [x - 5, y - 5],
        [x + 5, y + 5],
      ]
      return map!.queryRenderedFeatures(near, { layers }).at(0)
    }
    function handleClick(event: MapMouseEvent) {
      const hit = find(event)
      if (!hit) onOpen(null)
      else if (hit.layer.id === 'roads') onSelect(hit.properties.route)
      else onOpen(hit.properties.index, hit.properties.route)
    }
    function handleMove(event: MapMouseEvent) {
      map!.getCanvas().style.cursor = find(event) ? 'pointer' : ''
    }
    map.on('click', handleClick)
    map.on('mousemove', handleMove)
    return () => {
      map.off('click', handleClick)
      map.off('mousemove', handleMove)
    }
  }, [map, onSelect, onOpen])

  return (
    <div className={styles.map}>
      <div ref={box} className={styles.canvas} />
      {failed && (
        <p role="alert" className={styles.failed}>
          The background map could not be loaded. The route cards still work.
        </p>
      )}
      {checkpoint &&
        createPortal(
          <CheckpointDetails checkpoint={checkpoint} loadLb={plan!.request.load_lb} />,
          popupContent,
        )}
    </div>
  )
}

/** How far an element sticks out of a box, in pixels to the right and down. */
function overflow(element: HTMLElement, box: HTMLElement): [number, number] {
  const [inner, outer] = [element, box].map((item) => item.getBoundingClientRect())
  const margin = 12
  const right = Math.max(inner.right + margin - outer.right, 0)
  const left = Math.min(inner.left - margin - outer.left, 0)
  const down = Math.max(inner.bottom + margin - outer.bottom, 0)
  const up = Math.min(inner.top - margin - outer.top, 0)
  return [right || left, down || up]
}

const truck = createTruck()

function createTruck() {
  const element = document.createElement('div')
  element.className = styles.truck
  element.innerHTML =
    '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">' +
    '<path d="M2 6h12v10H2zM15 9h4l3 4v3h-7z"/><circle cx="6.5" cy="17" r="2.2"/>' +
    '<circle cx="17.5" cy="17" r="2.2"/></svg>'
  return new Marker({ element })
}
