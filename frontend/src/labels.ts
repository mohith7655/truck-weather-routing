import { MercatorCoordinate } from 'maplibre-gl'
import type { Map as MapView } from 'maplibre-gl'
import type { Trip } from './api/client'
import { labelSize, tripCamera } from './mapLayers'

interface Point {
  x: number
  y: number
}

const EDGE = 50 // pixels at every edge of the map, for the zoom buttons and the credits
const GAP = 12 // pixels between a label and its road, which leaves room for the checkpoints
const POINTS = 200 // for each road, which is enough to know where it is

// A label can stand above, below, to the right or to the left of a point. MapLibre names
// the edge that faces the road, so "bottom" means above it.
const SIDES = [
  { anchor: 'bottom', right: 0, down: -1 },
  { anchor: 'top', right: 0, down: 1 },
  { anchor: 'left', right: 1, down: 0 },
  { anchor: 'right', right: -1, down: 0 },
] as const

/**
 * Finds a clear place for the label of each route. It tries all four sides of many points on
 * the road and takes the place that is furthest from the other routes, without leaving the
 * map or touching another label.
 */
export function placeLabels(map: MapView, trip: Trip) {
  const [width, height] = labelSize()
  const { clientWidth, clientHeight } = map.getContainer()
  const isInside = ({ x, y }: Point) =>
    Math.abs(x) < (clientWidth - width) / 2 - EDGE &&
    Math.abs(y) < (clientHeight - height) / 2 - EDGE
  // How far apart two things are, measured in labels. Two labels touch below 1, and a label
  // covers a point below 0.5.
  const distance = (a: Point, b: Point) =>
    Math.max(Math.abs(a.x - b.x) / width, Math.abs(a.y - b.y) / height)

  // Points of each road, in pixels from the middle of the map. MapLibre could only tell where
  // they are now, while the map is still moving to the trip.
  const { center, zoom } = tripCamera(map, trip)
  const middle = MercatorCoordinate.fromLngLat(center)
  const worldWidth = 512 * 2 ** zoom
  const roads = trip.routes.map(({ checkpoints }) => {
    const line = checkpoints.flatMap((checkpoint) => checkpoint.line)
    const step = Math.ceil(line.length / POINTS)
    const points = line.filter((_, index) => index % step === 0)
    return points.map((position) => {
      const { x, y } = MercatorCoordinate.fromLngLat(position)
      return { position, x: (x - middle.x) * worldWidth, y: (y - middle.y) * worldWidth }
    })
  })

  const labels: Point[] = []
  return roads.map((road, index) => {
    // Both ends of the trip count too. So if there is only one route, its label is in the middle.
    const others = [...roads.filter((_, i) => i !== index).flat(), road[0], road.at(-1)!]
    // A label that hides a part of its own road gets a lower score. So it only does that when
    // every place beside the road is close to another route.
    const score = (place: Point) => {
      const room = Math.min(...others.map((other) => distance(place, other)))
      const hidesRoad = road.some((point) => distance(place, point) < 0.5)
      return hidesRoad ? Math.min(room, 0.6) : room
    }
    const places = road.flatMap(({ position, x, y }) =>
      SIDES.map(({ anchor, right, down }) => ({
        position,
        anchor,
        offset: [right * GAP, down * GAP] as [number, number],
        x: x + right * (width / 2 + GAP),
        y: y + down * (height / 2 + GAP),
      })),
    )
    const [best = places[0]] = places
      .filter((place) => isInside(place) && labels.every((label) => distance(place, label) >= 1))
      .map((place) => ({ ...place, score: score(place) }))
      .sort((a, b) => b.score - a.score)
    labels.push(best)
    return best
  })
}
