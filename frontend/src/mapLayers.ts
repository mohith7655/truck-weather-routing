import type { Feature, FeatureCollection } from 'geojson'
import { LngLat } from 'maplibre-gl'
import type { ExpressionSpecification, LineLayerSpecification, Map as MapView } from 'maplibre-gl'
import type { Trip } from './api/client'
import { clockTime } from './format'
import type { placeLabels } from './labels'
import { NO_FORECAST, RISK_LEVELS, riskLevel } from './risk'

const INK = '#12262b'
const ICON_PIXELS = 48
const RISKIEST_FIRST: ExpressionSpecification = ['-', ['get', 'level']]

/** Adds empty layers for the roads and checkpoints. RouteMap fills them for each trip. */
export function addLayers(map: MapView) {
  for (const { label, color, shape } of [...RISK_LEVELS, NO_FORECAST]) {
    map.addImage(label, drawIcon(shape, color), { pixelRatio: 2 })
  }
  map.addImage('dot', drawIcon(RISK_LEVELS[0].shape, '#fff'), { pixelRatio: 2 })
  map.addSource('roads', { type: 'geojson', data: collection([]) })
  map.addSource('checkpoints', { type: 'geojson', data: collection([]) })
  map.addSource('labels', { type: 'geojson', data: collection([]) })
  const [width, height] = labelSize()
  map.addImage('label', { width, height, data: new Uint8Array(4 * width * height) }) // see-through

  // Roads go under the names of the cities. The recommended route is drawn wider, and last.
  const firstName = map.getStyle().layers.find((layer) => layer.type === 'symbol')?.id
  const layout: LineLayerSpecification['layout'] = {
    'line-cap': 'round',
    'line-join': 'round',
    'line-sort-key': ['case', ['get', 'recommended'], 1, 0],
  }
  map.addLayer(
    {
      id: 'road-edges',
      type: 'line',
      source: 'roads',
      layout,
      paint: { 'line-color': INK, 'line-width': ['case', ['get', 'recommended'], 11, 5] },
    },
    firstName,
  )
  map.addLayer(
    {
      id: 'roads',
      type: 'line',
      source: 'roads',
      layout,
      paint: { 'line-color': ['get', 'color'], 'line-width': ['case', ['get', 'recommended'], 6, 3] },
    },
    firstName,
  )

  // MapLibre never lets these icons and texts overlap. The last layer gets its place first:
  // the icons of the selected route, then an invisible box behind the label of each route,
  // then the times, then the dots of the other routes. What has no room appears when the user
  // zooms in.
  map.addLayer({
    id: 'other-checkpoints',
    type: 'symbol',
    source: 'checkpoints',
    layout: {
      'icon-image': 'dot',
      'icon-size': ['interpolate', ['linear'], ['zoom'], 4, 0.25, 8, 0.5],
      'icon-padding': 5,
    },
  })
  map.addLayer({
    id: 'times',
    type: 'symbol',
    source: 'checkpoints',
    layout: {
      'symbol-sort-key': RISKIEST_FIRST,
      'text-field': ['get', 'time'],
      'text-font': ['Noto Sans Bold'],
      'text-size': 12,
      // Above a road that goes east or west, and to the right of any other road
      'text-anchor': ['case', ['get', 'eastWest'], 'bottom', 'left'],
      'text-offset': ['case', ['get', 'eastWest'], ['literal', [0, -1.3]], ['literal', [1.3, 0]]],
      'text-padding': 5,
    },
    paint: { 'text-color': INK, 'text-halo-color': '#fff', 'text-halo-width': 2 },
  })
  map.addLayer({
    id: 'labels',
    type: 'symbol',
    source: 'labels',
    layout: {
      'icon-image': 'label',
      'icon-anchor': ['get', 'anchor'],
      'icon-offset': ['array', 'number', 2, ['get', 'offset']],
      'icon-padding': 0,
      'icon-allow-overlap': true,
    },
  })
  map.addLayer({
    id: 'checkpoints',
    type: 'symbol',
    source: 'checkpoints',
    layout: {
      'symbol-sort-key': RISKIEST_FIRST,
      'icon-image': ['get', 'icon'],
      'icon-size': ['interpolate', ['linear'], ['zoom'], 4, 0.45, 8, 0.8],
      'icon-padding': 0,
    },
  })
}

/** One line for every checkpoint, so that each stretch of road can have its own color. */
export function roadData(trip: Trip | null) {
  return collection(
    (trip?.routes ?? []).flatMap(({ recommended, checkpoints }, route) =>
      checkpoints.map(({ risk, line }) => ({
        type: 'Feature',
        properties: { route, recommended, color: riskLevel(risk).color },
        geometry: { type: 'LineString', coordinates: line },
      })),
    ),
  )
}

export function checkpointData(trip: Trip | null) {
  return collection(
    (trip?.routes ?? []).flatMap(({ checkpoints }, route) =>
      checkpoints.map(({ risk, eta, time_zone, lon, lat, line }, index) => ({
        type: 'Feature',
        properties: {
          route,
          index,
          level: RISK_LEVELS.findIndex((level) => level.id === risk),
          icon: riskLevel(risk).label,
          time: index ? clockTime(eta, time_zone, {}) : '', // the truck covers the first one
          eastWest: goesEastWest(line),
        },
        geometry: { type: 'Point', coordinates: [lon, lat] },
      })),
    ),
  )
}

/** True if a stretch of road goes mostly to the east or west. A diagonal road doesn't count. */
function goesEastWest(line: [number, number][]) {
  const [startLon, startLat] = line[0]
  const [endLon, endLat] = line.at(-1)!
  return Math.abs(endLon - startLon) > 2 * Math.abs(endLat - startLat)
}

/** Where the labels of the routes stand. RouteMap draws the labels themselves. */
export function labelData(places: ReturnType<typeof placeLabels>) {
  return collection(
    places.map(({ position, anchor, offset }) => ({
      type: 'Feature',
      properties: { anchor, offset },
      geometry: { type: 'Point', coordinates: position },
    })),
  )
}

/** Whether the screen is as narrow as a phone. RouteMap.module.css uses the same width. */
const isPhone = () => window.innerWidth < 640

/** The width and height of the biggest label in pixels. On a phone, the labels are short. */
export const labelSize = () => (isPhone() ? [112, 34] : [136, 66])

/** Where the map has to be to show a whole trip, with some room around it. */
export function tripCamera(map: MapView, trip: Trip) {
  const points = trip.routes.flatMap((route) => route.checkpoints.flatMap(({ line }) => line))
  const lons = points.map(([lon]) => lon)
  const lats = points.map(([, lat]) => lat)
  const corners: [number, number, number, number] = [
    Math.min(...lons),
    Math.min(...lats),
    Math.max(...lons),
    Math.max(...lats),
  ]
  // On a phone, the credits take two lines at the bottom.
  const padding = { top: 56, right: 56, bottom: isPhone() ? 80 : 56, left: 56 }
  // In a tiny window there is no such place, so the map stays where it is.
  const { center = map.getCenter(), zoom = map.getZoom() } =
    map.cameraForBounds(corners, { padding }) ?? {}
  return { center: LngLat.convert(center), zoom }
}

function collection(features: Feature[]): FeatureCollection {
  return { type: 'FeatureCollection', features }
}

function drawIcon(shape: string, color: string) {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = ICON_PIXELS
  const context = canvas.getContext('2d')!
  context.translate(4, 4)
  context.scale(2, 2) // the shapes are drawn in a box of 20 by 20
  const path = new Path2D(shape)
  context.lineJoin = 'round'
  context.lineWidth = 3
  context.strokeStyle = INK
  context.stroke(path)
  context.fillStyle = color
  context.fill(path)
  return context.getImageData(0, 0, ICON_PIXELS, ICON_PIXELS)
}
