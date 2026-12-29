export { mealOf } from '../components/trip/tripState'
import { parseSSE } from '../components/trip/sse'
import { api, AUTH_EXPIRED_EVENT } from './client'
import axios from 'axios'

const API = String(api.defaults.baseURL || '/api')

/** `source_url` is the page the photo is on; `license` is null when its author gave none. */
/** `sample` is a photo of the dish or the kind of place, not of the place itself. */
export type PlacePhoto = { url: string; source_url: string | null; credit: string | null; license: string | null; sample?: boolean }
export type Place = {
  id: number; name: string; kind: string; lat: number; lon: number
  photo_url: string | null; outdoor: boolean; price: number
  open_hours?: Record<string, string[] | null>; description?: string  // mỗi cặp là một khung giờ; thiếu ở Itinerary lưu trước T4
  hours_known?: boolean; price_basis?: string | null; poi_id?: string | null; area?: string | null
  trust?: { code: string; vi: string; en: string }
  address?: string  // details are empty or missing on older trips; the second line is for a place to stay, whose price is per room per night
  details?: { photos?: PlacePhoto[]; tips?: string[]; cautions?: string[]; dishes?: string[]
    about?: string | null; links?: { url: string; label: string; seen_on: string | null }[]; people?: number; month?: string | null; fits?: string[]; position?: { source: string; ref: string }; hours_from?: 'map' | null
    sources?: { url: string; label: string | null; seen_on: string | null }[]
    stars?: number | null; website?: string | null; near?: string[]; price_source?: string | null; price_seen_on?: string | null }
  reasons?: { vi: string; en: string }[]
  rank_position?: number | null; rank_candidate_count?: number | null
}
export type Hub = { name: string; lat: number; lon: number }
export type Stop = {
  place_id: number; start_time: string; duration_min: number; reason: string; pinned: boolean; est_cost: number
  cost_basis?: string | null
}
export type Leg = {
  from_place_id: number | null; to_place_id: number | null  // null = Hub (sân bay/bến xe)
  distance_km: number; duration_min: number; mode: string; cost: number
  measured?: boolean | null  // false: no road came back, so the distance is an estimate from a straight line
}
export type WeatherForecast = {
  location?: string; forecast_date: string; precipitation_probability_pct: number; precipitation_sum_mm?: number
  temperature_2m_max_c?: number; temperature_2m_min_c?: number; weather_code?: number
  retrieved_at?: string
}
export type Day = {
  date: string | null; stops: Stop[]; legs: Leg[]; rain_chance: number | null
  weather_forecast?: WeatherForecast | null
}
export type Conflict = { kind: string; message: string; day_index: number | null; place_id: number | null }
export type Itinerary = {
  stay_place_id: number | null; days: Day[]; total_cost: number; conflicts: Conflict[]; summary: string
  cost_breakdown?: Record<'an_uong' | 'tham_quan' | 'cho_o' | 'di_chuyen', number> | null
  intents?: Record<string, boolean>; retention?: number | null  // thiếu ở Itinerary lưu trước lát A
}
export type GroupReview = {
  review_id: number; source_version: number; base_version: number; source_is_old: boolean
  feedback: string; summary: string; unresolved_feedback: string[]; changed: [number, number][]
  itinerary: Itinerary; places: Record<string, Place>
}
/** What the group review stream sends. The assistant has its own events in api/assistant.ts. */
export type AgentEvent =
  | { type: 'thinking'; text: string }
  | { type: 'group_review_preview'; review: GroupReview }
  | { type: 'error'; message: string; code?: 'stale_base' | 'http_error'; status?: number }

// Khớp MEALS ở server/app/rules.py: Stop an-uong bắt đầu trong khung giờ = bữa đó
export const vnd = (n: number) => n.toLocaleString('vi-VN') + 'đ'

/** Event kết thúc một lượt; thêm event mới ở server thì cân nhắc thêm vào đây. */
const isFinal = (e: AgentEvent) => e.type !== 'thinking'

async function readEvents(r: Response, skip: number, onEvent: (e: AgentEvent) => void) {
  const reader = r.body!.pipeThrough(new TextDecoderStream()).getReader()
  let buf = ''
  let count = 0
  let finished = false
  for (;;) {
    // Chỉ lỗi đọc mạng mới coi như luồng đóng sớm; lỗi lúc xử lý event phải ném ra để App báo.
    const chunk = await reader.read().catch(() => null)
    if (!chunk || chunk.done) break
    buf += chunk.value
    const { events, rest } = parseSSE(buf)
    buf = rest
    for (const e of events) {
      count += 1
      if (count <= skip) continue
      const ev = e as AgentEvent
      if (isFinal(ev)) finished = true
      onEvent(ev)
    }
  }
  return { count, finished }
}

async function streamSSE(path: string, body: unknown, onEvent: (e: AgentEvent) => void) {
  const r = await fetch(API + path, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (r.status === 401) { window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT)); throw new Error('unauthorized') }
  if (!r.ok || !r.body) {
    const body = await r.json().catch(() => ({}))
    const detail = body.detail ?? body.error?.message
    onEvent({ type: 'error', code: 'http_error', status: r.status,
      message: typeof detail === 'string' ? detail : `Lỗi máy chủ (${r.status})` })
    return
  }
  const { finished } = await readEvents(r, 0, onEvent)
  if (!finished) onEvent({ type: 'error', message: 'Kết nối bị ngắt giữa chừng, bạn thử lại nhé.' })
}

export const streamGroupReview = (tripId: number, sourceVersion: number, feedback: string,
  onEvent: (e: AgentEvent) => void) =>
  streamSSE(`/trips/${tripId}/group-reviews`, { source_version: sourceVersion, feedback }, onEvent)

export type DisruptionKind = 'closed' | 'disliked' | 'rain' | 'late'
export type DisruptionReq = { kind: DisruptionKind; day_index: number; stop_index?: number; minutes?: number }
export type ItineraryEvent = {
  itinerary: Itinerary; places: Record<string, Place>; trip_id: number; version: number
  changed?: [number, number][]  // [ngày, Stop] vừa đổi khi sửa lịch; lập mới thì không có
}
export type ProposalOption = {
  itinerary: Itinerary; places: Record<string, Place>; changed: [number, number][]
  metrics: {
    cost_delta: number; travel_min_delta: number; day_end_after: string; retention_after: number | null
    intents_kept: string[]; intents_lost: string[]
  }
  reason_codes: string[]; explanation: string; title: string; added: number[]
}
export type Proposal = { proposal_id: number; options?: ProposalOption[]; no_feasible?: string[] }

export async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  try {
    const response = await api.request<T>({ url: path, method, data: body })
    return response.data
  } catch (error) {
    if (axios.isAxiosError(error)) {
      if (error.response?.status === 401) throw new Error('unauthorized')
      const detail = error.response?.data?.detail ?? error.response?.data?.error?.message
      throw new ApiError(error.response?.status ?? 0, typeof detail === 'string' ? detail : detail?.message ?? 'Không kết nối được máy chủ.')
    }
    throw error
  }
}

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export const applyGroupReview = (tripId: number, reviewId: number) =>
  request<ItineraryEvent>(`/trips/${tripId}/group-reviews/${reviewId}/apply`, 'POST', {})

export const cancelGroupReview = (tripId: number, reviewId: number) =>
  request<{ review_id: number; status: 'cancelled' }>(`/trips/${tripId}/group-reviews/${reviewId}/cancel`, 'POST', {})

export const reportDisruption = (tripId: number, version: number, d: DisruptionReq) =>
  request<Proposal>(`/trips/${tripId}/disruptions`, 'POST', { version, ...d })

export const applyProposal = (tripId: number, proposalId: number, option: number) =>
  request<ItineraryEvent>(`/trips/${tripId}/proposals/${proposalId}/apply`, 'POST', { option })

const NO_FEASIBLE_TEXT: Record<string, { vi: string; en: string }> = {
  NO_CANDIDATE: { vi: 'Chưa có chỗ nào cùng loại để thay.', en: 'There is no similar place to swap in.' },
  NO_OPEN_CANDIDATE: { vi: 'Các chỗ tương tự đều đóng cửa vào giờ này.', en: 'Similar places are closed at that time.' },
  NOT_REACHABLE_IN_TIME: { vi: 'Các chỗ tương tự quá xa, không kịp giờ chặng sau.', en: 'Similar places are too far to reach the next stop in time.' },
  OVER_BUDGET: { vi: 'Chỗ thay sẽ làm vượt mức tiền của bạn.', en: 'A replacement would go over your spending limit.' },
  NEW_CONFLICT: { vi: 'Chỗ thay sẽ làm lịch bị trùng hoặc trễ giờ.', en: 'A replacement would make the times clash.' },
  NOTHING_OUTDOOR: { vi: 'Ngày này không có chặng ngoài trời nào cần đổi.', en: 'Nothing on this day is outdoors.' },
  NO_INDOOR_CANDIDATE: { vi: 'Không có chỗ trong nhà nào thay được.', en: 'There is no indoor place to swap in.' },
}
export const noFeasibleText = (codes: string[], locale: 'vi' | 'en' = 'vi') => codes.map((c) => NO_FEASIBLE_TEXT[c]?.[locale] ?? c)

export const optionPlaces = (o: ProposalOption): Place[] =>
  o.added.map((id) => o.places[id]).filter((p): p is Place => p !== undefined)

export const rainable = (day: Day, places: Record<string, Place>, pins: number[]) =>
  day.stops.some((s) => places[s.place_id]?.outdoor && !pins.includes(s.place_id))

export const signed = (n: number, unit: (x: number) => string, locale: 'vi' | 'en' = 'vi') =>
  n === 0 ? (locale === 'en' ? 'no change' : 'như cũ') : (n > 0 ? '+' : '−') + unit(Math.abs(n))

export type TripSummary = {
  id: number; spec: ChatTripSpec; created_at: string; destination_name: string | null
  /** The first photo in the latest version. */
  cover_url: string | null
}
export type ChatTripSpec = {
  fixed_visit?: import('../types').ClassRequest | null
  destination: string; days: number; start_date: string | null; budget: number | null; travelers: number
  brief?: import('../components/trip/assistant').Brief | null
  required_tags: string[]; preferred_tags: string[]; avoided_tags: string[]
  pace: 'thong-tha' | 'vua' | 'day'; travel_mode: string | null; origin_city: string | null
  arrival_mode: string | null; arrival_time: string | null; departure_time: string | null; last_day_end: string | null
}
export type TripView = {
  trip_id: number; trip: ChatTripSpec; center: [number, number]; version: number | null
  hub: Hub | null; itinerary: Itinerary | null; places: Record<string, Place>; versions: number[]; pinned_place_ids: number[]
}
export type Message = { role: 'user' | 'ai'; text: string; version: number | null }
export type RestoreEvent = ItineraryEvent & { pinned_place_ids: number[]; trip: ChatTripSpec; brief?: ChatTripSpec['brief'] }

export const listTrips = () => request<TripSummary[]>('/trips')
export const getTrip = (id: number, version?: number) =>
  request<TripView>(`/trips/${id}` + (version != null ? `?version=${version}` : ''))
export const getMessages = (id: number) => request<Message[]>(`/trips/${id}/messages`)
export const setPin = (tripId: number, placeId: number, pinned: boolean) =>
  request<{ pinned_place_ids: number[] }>(`/trips/${tripId}/pins`, 'PATCH', { place_id: placeId, pinned })
export const restoreVersion = (tripId: number, version: number) =>
  request<RestoreEvent>(`/trips/${tripId}/restore/${version}`, 'POST', {})

export function tripLabel(t: TripSummary, locale: 'vi' | 'en' = 'vi'): string {
  const days = locale === 'en' ? (t.spec.days === 1 ? 'day' : 'days') : 'ngày'
  const date = t.spec.start_date?.split('-').slice(1).reverse().join('/')
  return `${t.destination_name ?? t.spec.destination}, ${t.spec.days} ${days}${date ? ', ' + date : ''}`
}

