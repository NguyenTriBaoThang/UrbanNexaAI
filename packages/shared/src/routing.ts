// M2-02. Units are metres and seconds. GeoJSON uses longitude first.
export type TravelMode = 'motorcycle' | 'car' | 'driving' | 'walking' | 'bicycling' | 'transit'

export type RouteEndpoint = { id?: string | null } & (
  | { latitude: number; longitude: number; entrance_id?: string | null }
  | { entrance_id: string; latitude?: null; longitude?: null }
)

export interface RoutingContext {
  mode: TravelMode
  /** ISO 8601 timestamp with Z or an explicit UTC offset. */
  departure_at: string
  network_version?: string | null
}

export interface RouteRequest extends RoutingContext {
  origin: RouteEndpoint
  destination: RouteEndpoint
}

export type MatrixEndpoint = RouteEndpoint & { id: string }
export interface MatrixRequest extends RoutingContext {
  origins: MatrixEndpoint[]
  destinations: MatrixEndpoint[]
}

export type RouteMetrics =
  | { status: 'ok' | 'fallback_haversine'; distance_m: number; duration_sec: number }
  | { status: 'unavailable' | 'unreachable'; distance_m: null; duration_sec: null }

export interface RouteGeometry {
  type: 'LineString'
  coordinates: [longitude: number, latitude: number][]
}

export type RouteResult = RouteRequest & {
  source: string
  network_version: string | null
  reason_code?: string | null
  retry_after_sec?: number | null
  attribution?: string | null
  source_uri?: string | null
  is_realtime: boolean
  departure_applied: boolean
} & RouteMetrics & (
  | { status: 'ok'; geometry: RouteGeometry | null; duration_precision: 'second' | 'minute' }
  | { status: 'fallback_haversine'; geometry: null; duration_precision: 'second' | 'minute' }
  | { status: 'unavailable' | 'unreachable'; geometry: null; duration_precision: null }
)

export type MatrixCell = RouteMetrics & { origin_id: string; destination_id: string }
export interface MatrixResult extends RoutingContext {
  network_version: string | null
  cells: MatrixCell[]
}
