/**
 * Canonical cross-module contracts for UrbanNexaAI (M0-M5).
 * Synchronized with docs/API_CONTRACT.md and docs/DATA_DICTIONARY.md.
 */

export const PILOT_WARDS = ['Tân Định', 'Sài Gòn', 'Bến Thành', 'Cầu Ông Lãnh'] as const
export type PilotWard = (typeof PILOT_WARDS)[number]

export type ModuleCode = 'M0' | 'M1' | 'M2' | 'M3' | 'M4' | 'M5'

export interface ApiErrorDetail {
  field?: string
  message: string
}

export interface ApiErrorEnvelope {
  error: {
    code: string
    message: string
    details: ApiErrorDetail[]
    request_id: string
    diagnostics?: Record<string, unknown>
  }
}

export interface PagedResponse<T> {
  items: T[]
  total: number
  limit: number
  offset: number
  next_cursor: string | null
}

// M1: POI / Entrance / Slot
export interface EntranceSummary {
  entrance_id: string
  poi_id: string
  label: string
  access_type: 'main' | 'pedestrian' | 'dropoff' | 'wheelchair' | 'ticket_gate'
  latitude: number
  longitude: number
  is_primary: boolean
}

export interface POISummary {
  id: string
  name: string
  district: string | null
  latitude: number
  longitude: number
  h3_r9?: string | null
  category: string
  verification_status: string
  data_revision?: number
}

// M2-02 uses Routing.RouteRequest for a single leg and Routing.MatrixRequest for a matrix.
export type * as Routing from './routing'
export type { RouteResult, MatrixRequest } from './routing'

// M0 compatibility. Existing matrix consumers retain travel_mode and duration_s.
export type TravelMode = 'walking' | 'motorcycle' | 'driving' | 'transit'

export interface RouteEndpoint {
  id: string
  entrance_id?: string | null
  latitude: number
  longitude: number
}

/** @deprecated M0 called its matrix payload RouteRequest. Prefer Routing.MatrixRequest. */
export interface RouteRequest {
  origins: RouteEndpoint[]
  destinations: RouteEndpoint[]
  travel_mode: TravelMode
  departure_at: string
}

export interface MatrixCell {
  origin_id: string
  destination_id: string
  distance_m: number | null
  duration_s: number | null
  status: 'ok' | 'fallback_haversine' | 'unavailable'
}

export interface MatrixResult {
  network_version: string
  travel_mode: TravelMode
  departure_at: string
  cells: MatrixCell[]
}

// M3: AI Concierge
export interface StructuredTripRequest {
  trip_id?: number | null
  session_revision: number
  destination: string
  start_at: string
  end_at: string
  group_size: number
  budget_vnd: number
  travel_mode: TravelMode
  interests: string[]
}

// M4: 3D GeoViz & Shared Selection
export interface GeoVizCalibration {
  model_name: string
  display_name: string
  file_url: string
  latitude: number
  longitude: number
  altitude: number
  heading: number
  scale: number
  poi_id: string | null
}

// M5: Planner, Legs & Bookings
export type StopType = 'experience_slot' | 'poi_visit' | 'transit_waypoint'

export interface ItineraryLegContract {
  id: string
  from_stop_id: string
  to_stop_id: string
  travel_mode: TravelMode
  departure_at: string
  distance_m: number | null
  duration_s: number | null
  status: 'ok' | 'fallback_haversine' | 'unavailable'
  polyline?: string | null
  network_version: string
}

export interface PlanPreviewContract {
  itinerary_id: string
  version: number
  feasibility_status: 'feasible' | 'infeasible'
  feasibility_reasons: string[]
  estimated_cost_vnd: number
  total_distance_m: number
  total_travel_s: number
}

export interface SharedSelectionState {
  selectedPOIId: string | null
  selectedEntranceId: string | null
  selectedPlanId: string | null
  planVersion: number | null
  selectedLegId: string | null
  cursorTime?: string | null
  mapMode?: '2d' | '3d'
}
