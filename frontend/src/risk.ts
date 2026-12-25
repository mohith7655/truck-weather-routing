import type { Risk, Route } from './api/client'

export interface RiskLevel {
  id: Risk
  label: string
  color: string
  shape: string // an outline in a box of 20 by 20
}

// From best to worst. Every level has its own shape as well as its own color, so the page
// also works for people who can't tell the colors apart.
export const RISK_LEVELS: RiskLevel[] = [
  { id: 'low', label: 'Low', color: '#199c85', shape: 'M10 2.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 1 0 0-15z' },
  { id: 'moderate', label: 'Moderate', color: '#f7c315', shape: 'M10 2 19 17.5H1z' },
  { id: 'high', label: 'High', color: '#ee7a1a', shape: 'M10 1 19 10 10 19 1 10z' },
  { id: 'severe', label: 'Severe', color: '#c2232b', shape: 'M3 3h14v14H3z' },
  { id: 'no_travel', label: 'No Travel', color: '#45126a', shape: 'M6 1h8l5 5v8l-5 5H6l-5-5V6z' },
]

export const NO_FORECAST = {
  label: 'No forecast',
  color: '#8b989c',
  shape: 'M2 8h16v4H2z',
}

export function riskLevel(risk: Risk | null) {
  return RISK_LEVELS.find((level) => level.id === risk) ?? NO_FORECAST
}

/** The title of the best route. One with No Travel miles is never called "Recommended". */
export function bestTitle({ miles_by_risk }: Route) {
  return miles_by_risk.no_travel ? 'Least risky' : 'Recommended'
}

// Where each level starts. Django decides every risk with these same numbers. Here they
// only color the heatmap and explain the colors.
export const RISK_STARTS = {
  wind: { unit: 'mph', starts: [0, 25, 35, 45, 55] },
  rain: { unit: 'in/hr', starts: [0, 0.1, 0.25, 0.5, 1] },
  snow: { unit: 'in/hr', starts: [0, 0.5, 1, 2, 3] },
}

/** Heavy loads make strong wind more dangerous, just like the load rules in Django. */
export function windStartsWithLoad(loadLb: number) {
  if (loadLb > 40_000) return [0, 25, 35, 35, 45]
  if (loadLb > 30_000) return [0, 25, 35, 45, 45]
  return RISK_STARTS.wind.starts
}
