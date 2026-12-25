export const HOUR_MS = 60 * 60 * 1000
export const LETTERS = 'ABC' // the names of the routes, best first

/** A moment in the local time of a place, such as "Sat 1:05 PM MST". */
export function clockTime(
  moment: string | number,
  timeZone: string,
  parts: Intl.DateTimeFormatOptions = { weekday: 'short', timeZoneName: 'short' },
) {
  const format = { hour: 'numeric', minute: '2-digit', timeZone, ...parts } as const
  const text = new Intl.DateTimeFormat('en-US', format).format(new Date(moment))
  return text.replace(/ (?=[AP]M)/, '\u00a0') // keeps "PM" on the same line as the time
}

/** A length of time, such as "13 h 5 min". */
export function duration(minutes: number) {
  const whole = Math.round(minutes)
  const hours = Math.floor(whole / 60)
  return hours ? `${hours} h ${whole % 60} min` : `${whole} min`
}

/** A number with at most one decimal, such as "1,250.5" or "25". */
export function oneDecimal(value: number) {
  return value.toLocaleString('en-US', { maximumFractionDigits: 1 })
}

/** Rain or snow with every decimal of the forecast. 0.098 must not look like 0.10, because
 * that is where the next risk level starts. */
export function inches(value: number) {
  return value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 3 })
}
