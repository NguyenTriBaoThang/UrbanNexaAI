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

export function formatDurationSeconds(durationSec: number | null | undefined, locale = 'vi'): string {
  if (durationSec == null || !Number.isFinite(durationSec)) return '—'
  const total = Math.max(0, Math.round(durationSec))
  if (locale === 'en') {
    if (total < 60) return `${total} s`
    return `${Math.floor(total / 60)} min${total % 60 ? ` ${total % 60} s` : ''}`
  }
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

export type SurfaceGeometry =
  | { type: 'Polygon'; coordinates: number[][][] }
  | { type: 'MultiPolygon'; coordinates: number[][][][] }

/** Preserve separate buildings and inner rings when converting GeoJSON to Leaflet. */
export function leafletPolygons(geometry: SurfaceGeometry): [number, number][][][] {
  const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
  return polygons.map((polygon) =>
    polygon.map((ring) => ring.map(([lon, lat]): [number, number] => [lat, lon])),
  )
}

export function buildPlannerHref(params: {
  mode: SupportedUiMode
  originId?: string
  destinationId?: string
  originName?: string
  destinationName?: string
  departureIso?: string
}): string {
  const qs = new URLSearchParams()
  qs.set('mode', params.mode)
  if (params.destinationId) {
    qs.set('source', 'directions')
    qs.set('destination_id', params.destinationId)
    if (params.originId) qs.set('origin_id', params.originId)
  }
  if (params.originName) qs.set('origin', params.originName)
  if (params.destinationName) qs.set('destination', params.destinationName)
  if (params.departureIso) qs.set('departure_at', params.departureIso)
  return `/planner?${qs.toString()}`
}

export function vietnamDeparture(iso: string) {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/.test(iso)) return null
  const time = Date.parse(iso)
  if (!Number.isFinite(time)) return null
  // API responses may be UTC. Both local inputs and planner fields use Vietnam time.
  const local = new Date(time + 7 * 3600_000).toISOString()
  return { date: local.slice(0, 10), startTime: local.slice(11, 16) }
}

export function readPlannerLeg(params: URLSearchParams) {
  if (params.get('source') !== 'directions') return null
  const originId = params.get('origin_id') || ''
  const destinationId = params.get('destination_id')
  const [transport] = filterSelectableModes([params.get('mode') || ''])
  const departure = vietnamDeparture(params.get('departure_at') || '')
  if (!destinationId || destinationId === originId || !transport || !departure) return null
  return { originId, destinationId, transport, ...departure }
}

type PlacePoint = { id: string; latitude: number; longitude: number }
type Entrance = { entrance_id?: string | null; latitude?: number | null; longitude?: number | null }

export function routingPoint(place: PlacePoint | null, entrance?: Entrance | null, gps?: [number, number] | null) {
  if (gps) return { id: 'current-gps', latitude: gps[0], longitude: gps[1] }
  if (!place) return null
  if (entrance?.entrance_id && entrance.latitude != null && entrance.longitude != null) {
    return { id: place.id, entrance_id: entrance.entrance_id, latitude: entrance.latitude, longitude: entrance.longitude }
  }
  return { id: place.id, latitude: place.latitude, longitude: place.longitude }
}
