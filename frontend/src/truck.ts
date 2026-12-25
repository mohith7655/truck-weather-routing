import type { Checkpoint, Route } from './api/client'

type Point = [number, number] // longitude, latitude

/** Where the truck is on a route at a moment in time. */
export function truckAt({ checkpoints }: Route, time: number) {
  const next = checkpoints.findIndex((checkpoint) => Date.parse(checkpoint.eta) > time)
  if (next < 1) {
    // Before the start or after the end, the truck stands still.
    const arrived = next < 0
    const { lon, lat, mile, time_zone } = checkpoints.at(arrived ? -1 : 0)!
    return { position: [lon, lat] as Point, mile, timeZone: time_zone, arrived }
  }
  const from = checkpoints[next - 1]
  const to = checkpoints[next]
  const start = Date.parse(from.eta)
  const part = (time - start) / (Date.parse(to.eta) - start)
  return {
    position: pointAlong(roadBetween(from, to), part),
    mile: from.mile + (to.mile - from.mile) * part,
    timeZone: from.time_zone,
    arrived: false,
  }
}

/** The road between two checkpoints: the end of one line and the start of the next. */
function roadBetween(from: Checkpoint, to: Checkpoint) {
  const place = ({ line, lon, lat }: Checkpoint) =>
    line.findIndex((point) => point[0] === lon && point[1] === lat)
  return [...from.line.slice(place(from)), ...to.line.slice(0, place(to) + 1)]
}

/** Walks along a line and stops after a part of its length. */
function pointAlong(line: Point[], part: number): Point {
  const lengths = line.slice(1).map((point, i) => distance(line[i], point))
  let left = part * lengths.reduce((sum, length) => sum + length, 0)
  for (const [i, length] of lengths.entries()) {
    if (left < length) {
      const [a, b] = [line[i], line[i + 1]]
      return [a[0] + ((b[0] - a[0]) * left) / length, a[1] + ((b[1] - a[1]) * left) / length]
    }
    left -= length
  }
  return line.at(-1)!
}

function distance(a: Point, b: Point) {
  const squeeze = Math.cos((a[1] * Math.PI) / 180) // degrees of longitude are shorter
  return Math.hypot((b[0] - a[0]) * squeeze, b[1] - a[1])
}
