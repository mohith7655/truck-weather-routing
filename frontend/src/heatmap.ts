import type { CorridorWeather, Trip } from './api/client'
import { HOUR_MS } from './format'
import { RISK_LEVELS, RISK_STARTS, windStartsWithLoad } from './risk'

export type Cause = 'all' | 'wind' | 'rain' | 'snow'

export const LAST_HOUR = 48
const LONGEST_SIDE = 320 // pixels, before the map stretches the picture

/**
 * Turns the weather grid into a picture that can be drawn for any moment.
 *
 * The weather is known at the grid points, once an hour. Everything in between is worked
 * out from the nearest points and hours, which makes both the map and the slider smooth.
 */
export function createHeatmap(trip: Trip, weather: CorridorWeather, loadLb: number) {
  const { spacing, points } = trip.grid
  // Two extra rows and columns on each side give the picture room to fade out.
  const south = Math.round(Math.min(...points.map(({ lat }) => lat)) / spacing) - 2
  const west = Math.round(Math.min(...points.map(({ lon }) => lon)) / spacing) - 2
  const north = Math.round(Math.max(...points.map(({ lat }) => lat)) / spacing) + 2
  const east = Math.round(Math.max(...points.map(({ lon }) => lon)) / spacing) + 2
  const rows = north - south + 1
  const columns = east - west + 1
  const cellOf = points.map(
    ({ lat, lon }) =>
      (Math.round(lat / spacing) - south) * columns + Math.round(lon / spacing) - west,
  )

  const square = LONGEST_SIDE / Math.max(rows, columns) // the size of a grid square in pixels
  const width = Math.round((columns - 1) * square)
  const height = Math.round((rows - 1) * square)
  const top = mercator(north * spacing)
  const bottom = mercator(south * spacing)
  // The grid column and row of every pixel, such as 3.25
  const across = Array.from({ length: width }, (_, x) => ((x + 0.5) / width) * (columns - 1))
  const down = Array.from({ length: height }, (_, y) => {
    const latitude = latitudeOf(top + ((bottom - top) * (y + 0.5)) / height)
    return latitude / spacing - south
  })

  const context = createCanvas(width, height)
  // The corridor is a wide, soft brush stroke along every road. It is the shadow of a line
  // that lies outside the picture, because every browser can draw soft shadows.
  const corridor = createCanvas(width, height)
  corridor.lineWidth = 2 * square
  corridor.lineCap = corridor.lineJoin = 'round'
  corridor.shadowColor = 'black'
  corridor.shadowBlur = 0.6 * square
  corridor.shadowOffsetX = 2 * width
  for (const { checkpoints } of trip.routes) {
    checkpoints.forEach(({ line }, i) =>
      line.forEach(([lon, lat], j) => {
        const x = (lon / spacing - west) * (width / (columns - 1)) - 2 * width
        const y = ((mercator(lat) - top) / (bottom - top)) * height
        if (i + j === 0) corridor.moveTo(x, y)
        else corridor.lineTo(x, y)
      }),
    )
  }
  corridor.stroke()

  // Each value describes a whole hour of the clock, so it is most true in the middle of it.
  const firstMiddle = 0.5 - ((Date.parse(trip.departure) / HOUR_MS) % 1)

  /** The risk at a grid point as a number: 1.5 is halfway through Moderate. */
  function riskAt(point: number, hour: number, cause: Cause) {
    const wind = weather.wind_mph[point][hour]
    const rain = weather.rain_in_hr[point][hour]
    const snow = weather.snow_in_hr[point][hour]
    if (wind === null || rain === null || snow === null) return NaN
    if (cause === 'wind') return riskNumber(wind, RISK_STARTS.wind.starts)
    if (cause === 'rain') return riskNumber(rain, RISK_STARTS.rain.starts)
    if (cause === 'snow') return riskNumber(snow, RISK_STARTS.snow.starts)
    return Math.max(
      riskNumber(wind, windStartsWithLoad(loadLb)),
      riskNumber(rain, RISK_STARTS.rain.starts),
      riskNumber(snow, RISK_STARTS.snow.starts),
    )
  }

  /** Draws the weather at any moment, such as 6.5 hours after departure. */
  function draw(hour: number, cause: Cause) {
    const position = Math.min(Math.max(hour - firstMiddle, 0), LAST_HOUR)
    const before = Math.min(Math.floor(position), LAST_HOUR - 1)
    const part = position - before
    const risks = new Float32Array(rows * columns).fill(NaN)
    cellOf.forEach((cell, point) => {
      const now = riskAt(point, before, cause)
      risks[cell] = part ? now + (riskAt(point, before + 1, cause) - now) * part : now
    })

    const picture = enlarge(fillGaps(fillGaps(risks, columns), columns))
    const image = context.createImageData(width, height)
    for (let pixel = 0; pixel < picture.length; pixel++) {
      if (Number.isNaN(picture[pixel])) continue // no forecast, so this stays see-through
      const color = Math.round(picture[pixel] * RAMP_STEPS) * 4
      image.data[pixel * 4] = RAMP[color]
      image.data[pixel * 4 + 1] = RAMP[color + 1]
      image.data[pixel * 4 + 2] = RAMP[color + 2]
      image.data[pixel * 4 + 3] = RAMP[color + 3]
    }
    context.putImageData(image, 0, 0)
    context.globalCompositeOperation = 'destination-in' // keep only what is in the corridor
    context.drawImage(corridor.canvas, 0, 0)
  }

  /** Stretches a table of grid cells to the size of the picture: first the rows, then down. */
  function enlarge(cells: Float32Array) {
    const wide = new Float32Array(rows * width)
    for (let i = 0; i < wide.length; i++) {
      wide[i] = curve(cells, Math.floor(i / width) * columns, 1, columns, across[i % width])
    }
    const picture = new Float32Array(height * width)
    for (let i = 0; i < picture.length; i++) {
      picture[i] = curve(wide, i % width, width, rows, down[Math.floor(i / width)])
    }
    return picture
  }

  const [w, e] = [west * spacing, east * spacing]
  const [s, n] = [south * spacing, north * spacing]
  const corners: [Corner, Corner, Corner, Corner] = [[w, n], [e, n], [e, s], [w, s]]
  return { canvas: context.canvas, corners, draw }
}

type Corner = [number, number]

/** False when the forecast ends before this hour. The heatmap is empty then. */
export function hasForecast(weather: CorridorWeather, hour: number) {
  return weather.wind_mph.some((values) => values[Math.round(hour)] !== null)
}

/**
 * Reads a value between two cells, on the smooth curve through them and their neighbors
 * (Catmull-Rom). It never goes above or below the two cells, so no weather is made up.
 *
 * The cells are "count" numbers in a longer list, "step" places apart.
 */
function curve(list: Float32Array, start: number, step: number, count: number, position: number) {
  const i = Math.min(Math.floor(position), count - 2)
  const t = position - i
  const b = list[start + i * step]
  const c = list[start + (i + 1) * step]
  if (b === c) return b
  const a = i > 0 ? list[start + (i - 1) * step] : b
  const d = i + 2 < count ? list[start + (i + 2) * step] : c
  const value =
    b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)))
  return Math.min(Math.max(value, Math.min(b, c)), Math.max(b, c))
}

/** Gives each empty cell the average of its neighbors, for the edge of the corridor. */
function fillGaps(cells: Float32Array, columns: number) {
  return cells.map((cell, i) => {
    if (!Number.isNaN(cell)) return cell
    let sum = 0
    let count = 0
    for (const row of [-columns, 0, columns]) {
      for (const column of [-1, 0, 1]) {
        const neighbor = cells[i + row + column]
        if (neighbor >= 0) {
          sum += neighbor
          count++
        }
      }
    }
    return count ? sum / count : NaN
  })
}

/** Turns a value into a number from 0 (nothing) to 4 (No Travel), using the level starts. */
function riskNumber(value: number, starts: number[]) {
  let level = 0
  while (level < 4 && value >= starts[level + 1]) level++
  if (level === 4) return 4.5
  return level + (value - starts[level]) / (starts[level + 1] - starts[level])
}

// Web maps stretch the north more than the south. These two follow that (Mercator) stretch.
function mercator(latitude: number) {
  return Math.log(Math.tan(Math.PI / 4 + (latitude * Math.PI) / 360))
}

function latitudeOf(position: number) {
  return (Math.atan(Math.exp(position)) * 360) / Math.PI - 90
}

function createCanvas(width: number, height: number) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  return canvas.getContext('2d')!
}

// A table of colors for risk numbers from 0 to 5, so that drawing only has to look them up.
// Low fades in from nothing, so calm areas stay clear. The other levels keep one color, with
// a short blend where they meet.
const RAMP_STEPS = 100
const STRENGTH = [0.45, 0.62, 0.68, 0.72, 0.78]
const RAMP = createRamp()

function createRamp() {
  const ramp = new Uint8ClampedArray((5 * RAMP_STEPS + 1) * 4)
  for (let step = 0; step <= 5 * RAMP_STEPS; step++) {
    const risk = step / RAMP_STEPS
    const level = Math.min(Math.floor(risk + 0.1), 4)
    const blend = Math.min(Math.max((risk + 0.1 - level) / 0.2, 0), 1)
    const [from, to] = [Math.max(level - 1, 0), level]
    const mix = (a: number, b: number) => a + (b - a) * blend
    const [a, b] = [rgb(RISK_LEVELS[from].color), rgb(RISK_LEVELS[to].color)]
    const strength = level === 0 ? STRENGTH[0] * (0.1 + risk) : mix(STRENGTH[from], STRENGTH[to])
    ramp.set([mix(a[0], b[0]), mix(a[1], b[1]), mix(a[2], b[2]), strength * 255], step * 4)
  }
  return ramp
}

function rgb(hex: string) {
  return [1, 3, 5].map((start) => parseInt(hex.slice(start, start + 2), 16))
}
