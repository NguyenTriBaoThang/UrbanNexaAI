// Pure helpers for M2-16 Route UI. Never computes travel ETA client-side.

import type { RouteGeometry, RouteResult } from '../../types/routing'

export type SupportedUiMode = 'walking' | 'motorcycle' | 'car'

export function filterSelectableModes(supportedModes: readonly string[] | undefined): SupportedUiMode[] {
  const allowed: SupportedUiMode[] = ['walking', 'motorcycle', 'car']
  if (!supportedModes?.length) return []
  return allowed.filter((mode) => supportedModes.includes(mode))
}

export function formatDistanceMeters(distanceM: number | null | undefined): string {
  if (distanceM == null || !Number.isFinite(distanceM)) return '—'
  if (distanceM >= 1000) return `${(distanceM / 1000).toFixed(2)} km`
  return `${Math.round(distanceM)} m`
}

export function formatDurationSeconds(durationSec: number | null | undefined): string {
  if (durationSec == null || !Number.isFinite(durationSec)) return '—'
  const total = Math.max(0, Math.round(durationSec))
  if (total < 60) return `${total} giây`
  const mins = Math.floor(total / 60)
  const secs = total % 60
  return secs > 0 ? `${mins} phút ${secs} giây` : `${mins} phút`
}

/** Convert backend GeoJSON LineString ([lon, lat]) to Leaflet ([lat, lon]) strictly for ok routes. */
export function leafletPositionsFromRoute(result: Pick<RouteResult, 'status' | 'geometry'> | null | undefined): [number, number][] {
  if (!result || result.status !== 'ok') return []
  const geometry: RouteGeometry | null | undefined = result.geometry
  if (!geometry || geometry.type !== 'LineString' || !Array.isArray(geometry.coordinates) || geometry.coordinates.length < 2) {
    return []
  }
  return geometry.coordinates
    .filter((pair) => Array.isArray(pair) && pair.length === 2 && Number.isFinite(pair[0]) && Number.isFinite(pair[1]))
    .map(([lon, lat]) => [lat, lon])
}

export function buildPlannerHref(params: {
  mode: SupportedUiMode
  originName?: string
  destinationName?: string
  departureIso?: string
}): string {
  const qs = new URLSearchParams()
  qs.set('mode', params.mode)
  if (params.originName) qs.set('origin', params.originName)
  if (params.destinationName) qs.set('destination', params.destinationName)
  if (params.departureIso) qs.set('departure_at', params.departureIso)
  return `/planner?${qs.toString()}`
}
