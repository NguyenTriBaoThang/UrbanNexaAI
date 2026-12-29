/** Typed API client for M5 Top-5 Multi-Objective Optimizer and M3 Context-Aware AI Concierge. */

import type { StopFacts } from '../components/trip/stopFacts'
import type { StopReason } from '../types'
import { api } from './client'

export type TravelMode = 'walking' | 'motorcycle' | 'car' | 'driving' | 'transit'
export type StopKind = 'FREE_VISIT' | 'BOOKED_SLOT'

export interface GeoPoint {
  latitude: number
  longitude: number
  label?: string | null
  poi_id?: string | null
  entrance_id?: string | null
}

export interface SlotLock {
  poi_id?: string | null
  experience_id?: string | null
  slot_id: string
}

/** Label ids without their group ("cap_doi", not "ai:cap_doi"). The allowed ones are in components/trip/tripRequest.ts. */
export interface TripTaste {
  companions: string | null
  likes: string[]
  identity: string | null
  vibe: string[]
  avoid: string[]
  vegetarian: boolean
  pace: 'thong_tha' | 'vua' | 'day'
}

export interface LocalText {
  code: string
  vi: string
  en: string
}

export interface StructuredTripRequest {
  origin: GeoPoint
  destination: GeoPoint
  start_at: string
  end_at: string
  group_size: number
  budget_vnd: number
  travel_mode: TravelMode
  /** Left out when there is a taste: its likes decide. */
  intent_weights?: Record<string, number>
  taste?: TripTaste | null
  must_visit_poi_ids?: string[]
  must_visit_experience_ids?: string[]
  prefer_poi_ids?: string[]
  /** Set by the chat, for places the visitor turned down. */
  excluded_poi_ids?: string[]
  locked_slots?: SlotLock[]
  buffer_min?: number
  require_wheelchair?: boolean
  indoor_only_if_rain?: boolean
  prefer_indoor?: boolean
  activity_roles?: Array<'an_sang' | 'an_trua' | 'an_toi' | 'trien_lam'>
  max_stops?: number
  verify_final_routes?: boolean
  request_revision?: number
}

export interface M5Stop extends StopFacts {
  stop_id: string
  order: number
  stop_kind: StopKind
  poi_id: string
  poi_name: string
  category: string
  latitude: number
  longitude: number
  entrance_id?: string | null
  entrance_label?: string | null
  experience_id?: string | null
  experience_name?: string | null
  slot_id?: string | null
  slot_version?: number | null
  arrival_at: string
  service_start_at: string
  departure_at: string
  travel_sec_from_prev: number
  wait_sec: number
  service_duration_sec: number
  cost_unknown: boolean
  hours_known: boolean
  taste_reasons: StopReason[]
  taste_caution?: StopReason | null
  diet_note?: string | null
  is_must: boolean
  is_locked_slot: boolean
  availability_status: string
  remaining_seats?: number | null
  verification_status: string
  reasons: string[]
}

export interface M5Leg {
  leg_id: string
  leg_order: number
  from_id: string
  to_id: string
  from_label?: string | null
  to_label?: string | null
  travel_mode: TravelMode
  departure_at: string
  distance_m?: number | null
  duration_sec: number
  status: string
  is_estimated: boolean
  network_version: string
}

export interface UtilityBreakdown {
  formula_version: string
  fit_score: number
  travel_efficiency: number
  budget_efficiency: number | null
  wait_efficiency: number
  weights_used: Record<string, number>
  coverage_by_group: Record<string, number>
  total_utility: number
  note: string
}

export interface M5PlanCandidate {
  plan_id: string
  version: number
  rank: number
  canonical_signature: string
  stops: M5Stop[]
  legs: M5Leg[]
  total_cost_vnd: number
  cost_estimated: boolean
  unknown_price_count: number
  total_travel_sec: number
  total_wait_sec: number
  total_service_sec: number
  estimated_return_at: string
  buffer_min: number
  utility: UtilityBreakdown
  mmr_score?: number | null
  max_jaccard_to_prior: number
  pareto_nondominated: boolean
  strengths: string[]
  trade_offs: string[]
  confidence_level: 'high' | 'medium' | 'low'
  preview_disclaimer: string
  is_booking_confirmed: boolean
  route_verified: boolean
  data_version: string
  network_version: string
}

export interface M5Top5Response {
  request_id: string
  request_revision: number
  solver_mode: string
  search_status: string
  requested_count: number
  returned_count: number
  fewer_than_five_reason?: string | null
  plans: M5PlanCandidate[]
  notices: LocalText[]
  infeasibility_reasons: string[]
  evaluated_candidates_count: number
  feasible_pool_count: number
  pareto_front_count: number
  dominated_filtered_count: number
  elapsed_ms: number
  data_version: string
  network_version: string
  selection_event?: Record<string, unknown> | null
}

export interface ClarificationChip {
  field: string
  label: string
  value: unknown
  input_type: string
}

export interface POIEvidenceCard {
  poi_id: string
  name: string
  branch_label?: string | null
  category: string
  district?: string | null
  ward?: string | null
  address: string
  latitude: number
  longitude: number
  entrance_id?: string | null
  entrance_label?: string | null
  price_vnd?: number | null
  price_unknown: boolean
  cost_basis: StopFacts['cost_basis']
  price_level?: string | null
  opening_hours?: string | null
  open_state: string
  verified_at?: string | null
  source_url?: string | null
  confidence: 'high' | 'medium' | 'low'
  verification_status: string
  trust: StopFacts['trust']
  people_count?: number | null
  taste_reasons?: StopReason[]
  taste_caution?: StopReason | null
  diet_note?: string | null
  unknown_flags: string[]
  rank_score: number
  rank_reasons: string[]
  distance_m?: number | null
}

export interface M3RouteCard {
  origin_label: string
  destination_label: string
  travel_mode: TravelMode
  distance_m?: number | null
  duration_sec?: number | null
  status: string
  is_estimated: boolean
  network_version: string
}

export interface M3TimePositionCard {
  query_time: string
  status: string
  label: string
  plan_id?: string | null
  plan_version?: number | null
  uncertainty_note: string
}

export interface M3BookingPreviewCard {
  slot_id: string
  experience_id: string
  poi_id: string
  poi_name: string
  experience_name: string
  slot_start_at: string
  slot_end_at: string
  remaining_seats?: number | null
  slot_version: number
  amount_vnd: number
  requires_user_confirmation: boolean
  disclaimer: string
}

export interface M3ConciergeResponse {
  extracted_slots?: { fixed_visit?: import('../types').ClassRequest | null }
  conversation_id: string
  request_revision: number
  assistant_mode: string
  prompt_version?: string | null
  fallback_version?: string | null
  intent: {
    primary_intent: string
    intents: string[]
    confidence: number
    actions: string[]
  }
  reply: string
  structured_request?: StructuredTripRequest | null
  /** What the request holds that the visitor never said. */
  assumptions?: LocalText[]
  clarification_question?: string | null
  clarification_chips: ClarificationChip[]
  poi_cards: POIEvidenceCard[]
  route_card?: M3RouteCard | null
  plan_previews: M5PlanCandidate[]
  notices?: LocalText[]
  fewer_than_five_reason?: string | null
  edit_diff_preview?: {
    cost_delta_vnd: number | null
    travel_delta_sec: number
    added_poi_ids: string[]
    removed_poi_ids: string[]
    preserved_booked_slot_ids: string[]
    reasons: string[]
  } | null
  requires_edit_confirmation: boolean
  time_position_card?: M3TimePositionCard | null
  departure_suggestion?: {
    best_grid_departure?: string | null
    latest_feasible_departure?: string | null
    disclaimer?: string
  } | null
  booking_preview_cards: M3BookingPreviewCard[]
  selection_event?: Record<string, unknown> | null
  tools_invoked: string[]
  grounding: {
    is_grounded: boolean
    grounded_claim_ratio: number
    unsupported_claims: string[]
  }
  security_flagged: boolean
  latency_ms: number
}

export class M3M5ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'M3M5ApiError'
    this.status = status
    this.code = code
  }
}

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  })
  const text = await res.text()
  let data: Record<string, unknown> | null = null
  let parseFailed = false
  if (text.trim().length > 0) {
    try {
      data = JSON.parse(text) as Record<string, unknown>
    } catch {
      parseFailed = true
    }
  }
  if (!res.ok) {
    const errObj = (data?.error && typeof data.error === 'object' ? data.error : null) as Record<string, unknown> | null
    const detailObj = (data?.detail && typeof data.detail === 'object' ? data.detail : null) as Record<string, unknown> | null
    const code =
      (typeof errObj?.code === 'string' && errObj.code) ||
      (typeof detailObj?.code === 'string' && detailObj.code) ||
      `HTTP_${res.status}`
    const rawMsg =
      errObj?.message ??
      detailObj?.message ??
      (typeof data?.detail === 'string' ? data.detail : null) ??
      (parseFailed ? text.slice(0, 200) : null) ??
      `HTTP ${res.status}`
    const msg = typeof rawMsg === 'string' ? rawMsg : JSON.stringify(rawMsg)
    throw new M3M5ApiError(res.status, code, msg)
  }
  if (parseFailed || data === null) {
    throw new M3M5ApiError(res.status, 'INVALID_JSON_RESPONSE', 'Server returned invalid JSON response.')
  }
  return data as unknown as T
}

export async function fetchM5Top5(payload: StructuredTripRequest): Promise<M5Top5Response> {
  return (await api.post<M5Top5Response>('/itineraries/top5', payload, { timeout: 60000 })).data
}

/** Saves the plan as a trip and holds no seats: the traveller books each stop from the trip page. */
export async function saveM5Plan(plan: M5PlanCandidate, tripRequest: StructuredTripRequest): Promise<{ itinerary_id: string }> {
  return (await api.post<{ itinerary_id: string }>('/itineraries/top5/select-and-hold', {
    plan,
    trip_request: tripRequest,
    // The same plan saved twice is one trip.
    idempotency_key: `planner-save-${plan.plan_id}`,
    expected_data_version: plan.data_version,
    expected_slot_versions: Object.fromEntries(plan.stops.flatMap((stop) =>
      stop.slot_id && stop.slot_version != null ? [[stop.slot_id, stop.slot_version]] : [])),
    confirm_hold: false,
  }, { timeout: 60000 })).data
}

export function sendM3ConciergeMessage(
  body: {
    message: string
    conversation_id?: string | null
    language?: 'vi' | 'en'
    selected_poi_id?: string | null
    selected_plan_id?: string | null
    selected_plan_version?: number | null
  },
  signal?: AbortSignal,
): Promise<M3ConciergeResponse> {
  return apiJson<M3ConciergeResponse>('/api/chat/concierge', {
    method: 'POST',
    body: JSON.stringify(body),
    signal,
  })
}

export function confirmM3Edit(conversationId: string, expectedRevision: number, confirm: boolean): Promise<{ applied: boolean; request_revision: number }> {
  return apiJson(`/api/chat/conversations/${encodeURIComponent(conversationId)}/confirm-edit`, {
    method: 'POST',
    body: JSON.stringify({ expected_revision: expectedRevision, confirm }),
  })
}
