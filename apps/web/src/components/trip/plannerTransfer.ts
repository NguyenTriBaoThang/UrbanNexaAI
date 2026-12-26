import type { ClassRequest, Experience } from '../../types'
import type { StructuredTripRequest } from '../../api/m3m5'

// Planner's date/time fields always use Vietnam time, including when the API returns UTC.
export function conciergeDraft(request: StructuredTripRequest, visit?: ClassRequest | null) {
  const local = (iso: string) => new Date(Date.parse(iso) + 7 * 3600000).toISOString()
  const start = local(request.start_at)
  const end = local(request.end_at)
  return {
    date: start.slice(0, 10), durationDays: inclusiveDays(start.slice(0, 10), end.slice(0, 10)),
    startTime: start.slice(11, 16), endTime: end.slice(11, 16),
    groupSize: request.group_size, budget: request.budget_vnd,
    transport: request.travel_mode === 'driving' ? 'car' : request.travel_mode,
    intents: Object.keys(request.intent_weights).filter(key => request.intent_weights[key] > 0),
    originId: '', destinationId: '', lockedPois: request.must_visit_poi_ids ?? [],
    selected: [], demo: false, chatContext: null,
    fixedVisit: visit ?? null, concierge: request,
  }
}

type Point = { name: string; latitude: number; longitude: number }
type Stop = Point & { placeId: number }
type Poi = Point & { id: string }

const normalized = (name: string) => name.normalize('NFC').trim().replace(/\s+/g, ' ').toLocaleLowerCase('vi')

// A numeric Chat place ID is not a catalog ID. Never match an ambiguous branch by name alone.
export function matchChatStops(stops: Stop[], selected: number[], pois: Poi[]) {
  const wanted = new Set(selected)
  const ids = new Set<string>()
  const missing = new Set<string>()
  for (const stop of stops) {
    if (!wanted.has(stop.placeId)) continue
    const name = normalized(stop.name)
    const matches = pois.filter(poi => normalized(poi.name) === name
      && Math.hypot(poi.latitude - stop.latitude, poi.longitude - stop.longitude) <= 0.0008)
    if (matches.length === 1) ids.add(matches[0].id)
    else missing.add(stop.name)
  }
  return { ids: [...ids], missing: [...missing] }
}

/** Whether a place linked with ?poi= is missing from the places the planner can schedule. */
export const hasUnusableLock = (linked: string[], offered: { id: string }[]) =>
  linked.some(id => !offered.some(poi => poi.id === id))

export function inclusiveDays(start: string, end: string) {
  const days = (Date.parse(end) - Date.parse(start)) / 86400000
  return Number.isFinite(days) ? Math.max(1, Math.round(days) + 1) : 1
}

function subject(name: string) {
  return normalized(name).normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/g, 'd')
    .replace(/\b(pottery|ceramics)\b/g, 'gom').split(/[^a-z0-9]+/)
    .filter(word => word && !['lop', 'lam', 'class', 'workshop'].includes(word))
}

type ClassQuery = {
  visit?: ClassRequest | null
  start: string
  end: string
  group: number
  budget: number
  locale: string
  slotIds?: string[]
  stops?: Stop[]
  pois?: Poi[]
}

// Resolve on every preview. A numbered Chat place ID is never an inventory ID.
export async function resolveClassSlot(
  { visit, start, end, group, budget, locale, slotIds, stops = [], pois = [] }: ClassQuery,
  load: (params: Record<string, string | number | boolean>) => Promise<Experience[]>,
) {
  if (!visit) return null
  const time = visit.start_time
  const unavailable = () => new Error(locale === 'en'
    ? 'No unique available slot for ' + visit.name + ' at ' + time + ' for ' + group + ' people. Check the date, venue and seats.'
    : 'Chưa xác định được duy nhất một ca ' + visit.name + ' lúc ' + time + ' cho ' + group + ' người. Kiểm tra ngày, địa điểm và số chỗ.')
  const day = visit.day ?? 1
  const localDay = new Date(Date.parse(start) + 7 * 3600000 + (day - 1) * 86400000)
  if (!Number.isFinite(localDay.getTime())) throw unavailable()
  const at = Date.parse(localDay.toISOString().slice(0, 10) + 'T' + time + ':00+07:00')
  if (!Number.isFinite(at) || at < Date.parse(start) || !(at < Date.parse(end))) throw unavailable()
  const poi = visit.place_id == null ? undefined : matchChatStops(stops, [visit.place_id], pois)
  if (poi && (poi.missing.length || poi.ids.length !== 1)) throw unavailable()
  const activities = await load({
    start_at: start, end_at: end, group_size: group, total_budget_vnd: budget, verified_only: true,
    ...(poi ? { poi_id: poi.ids[0] } : {}),
  })
  const terms = subject(visit.name)
  const matches = activities.flatMap(activity => {
    if (poi && activity.poi_id !== poi.ids[0]) return []
    const words = subject(activity.name)
    if (!terms.length || !terms.every(term => words.includes(term))) return []
    return activity.slots.filter(slot => {
      if (slotIds && !slotIds.includes(slot.id)) return false
      const seats = slot.available_remaining === undefined ? slot.available_reported : slot.available_remaining
      return Date.parse(slot.start_at) === at && Date.parse(slot.end_at) <= Date.parse(end)
        && ['available', 'open'].includes(slot.status) && seats != null && seats >= group
    }).map(slot => ({ slot_id: slot.id, experience_id: activity.id, poi_id: activity.poi_id }))
  })
  if (matches.length !== 1) throw unavailable()
  return matches[0]
}
