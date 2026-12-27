import type { ClassRequest, Experience } from '../../types'
import type { SlotLock, StructuredTripRequest } from '../../api/m3m5'
import type { TripDraft } from '../../journey'
import { readTaste } from './tripRequest'

// Planner's date/time fields always use Vietnam time, including when the API returns UTC.
/** `concierge` keeps the whole request, so that what the form does not show (kept seats, places left out) is still asked for. */
export function conciergeDraft(request: StructuredTripRequest, visit?: ClassRequest | null, chatNames: ChatNames = { places: {}, sessions: {} }) {
  const local = (iso: string) => new Date(Date.parse(iso) + 7 * 3600000).toISOString()
  const start = local(request.start_at)
  const end = local(request.end_at)
  return {
    date: start.slice(0, 10), durationDays: inclusiveDays(start.slice(0, 10), end.slice(0, 10)),
    startTime: start.slice(11, 16), endTime: end.slice(11, 16),
    groupSize: request.group_size, budget: request.budget_vnd,
    transport: request.travel_mode === 'driving' ? 'car' : request.travel_mode,
    intents: plannerInterests([...(request.taste?.likes ?? []), ...Object.entries(request.intent_weights ?? {}).flatMap(([key, weight]) => weight > 0 ? [key] : [])]),
    taste: readTaste(request.taste),
    originId: '', destinationId: '', lockedPois: request.must_visit_poi_ids ?? [],
    selected: [], demo: false, chatContext: null,
    fixedVisit: visit ?? null, concierge: request, chatNames,
  }
}

/** What the chat calls the places and sessions of a request, which holds only their ids. */
export type ChatNames = { places: Record<string, string>; sessions: Record<string, { name: string; start_at: string }> }
type Kept = Pick<TripDraft, 'date' | 'concierge' | 'fixedVisit' | 'chatNames'>

const vietnamDay = (iso: string) => new Date(Date.parse(iso) + 7 * 3600000).toISOString().slice(0, 10)

/** On another day only what is booked stays. The chat also locks the sessions of the plan that was open, which nobody asked for. */
const locksInForce = ({ date, concierge }: Kept, booked: string[]): SlotLock[] =>
  (concierge?.locked_slots ?? []).filter((lock) => date === vietnamDay(concierge!.start_at) || booked.includes(lock.slot_id))

/** The sessions the plans must have, besides the class that was asked for. */
export function keptSessions(draft: Kept, booked: string[]) {
  const visit = draft.fixedVisit
  return locksInForce(draft, booked).map((lock) => ({ slot_id: lock.slot_id, name: '', start_at: '', ...draft.chatNames?.sessions[lock.slot_id] }))
    .filter(({ slot_id, ...session }) => !visit || !isClass(visit, session))
}

/** The trip without the class to keep. */
export const dropClass = <T extends Kept>(draft: T): T => {
  const { fixedVisit: visit, concierge, chatNames } = draft
  const isKept = (id: string) => Boolean(visit && chatNames?.sessions[id] && isClass(visit, chatNames.sessions[id]))
  return { ...draft, fixedVisit: null, concierge: concierge && { ...concierge, locked_slots: concierge.locked_slots?.filter((lock) => !isKept(lock.slot_id)) } }
}

function isClass(visit: ClassRequest, session: { name: string; start_at: string }) {
  const words = subject(session.name)
  return Boolean(session.start_at) && new Date(Date.parse(session.start_at) + 7 * 3600000).toISOString().slice(11, 16) === visit.start_time
    && subject(visit.name).every((term) => words.includes(term))
}

/** The sessions to ask for. The class to keep is looked up again on another day. */
export async function slotLocks(
  draft: Kept, { booked, ...query }: Omit<ClassQuery, 'visit' | 'slotIds' | 'experienceIds'> & { booked: string[] },
  load: (params: Record<string, string | number | boolean>) => Promise<Experience[]>,
): Promise<SlotLock[]> {
  const locks = locksInForce(draft, booked)
  const known = draft.concierge?.locked_slots ?? []
  const sameDay = draft.concierge && draft.date === vietnamDay(draft.concierge.start_at)
  const lock = await resolveClassSlot({
    ...query, visit: draft.fixedVisit,
    slotIds: sameDay && known.length ? known.map((item) => item.slot_id) : undefined,
    experienceIds: known.flatMap((item) => item.experience_id ?? []),
  }, load)
  return !lock || locks.some((item) => item.slot_id === lock.slot_id) ? locks : [...locks, lock]
}

/** What the chat was told and the planner for several days does not take. */
export function unusedInDays(
  { concierge, taste, lockedPois }: Pick<TripDraft, 'concierge' | 'taste' | 'lockedPois'>,
  { t, taste: name }: { t: (key: string) => string; taste: (group: string, code: string) => string },
): string[] {
  if (!concierge) return []
  const list = (label: string, group: string, codes: string[]) => codes.length ? [`${label}: ${codes.map((code) => name(group, code)).join(', ')}`] : []
  const open = (ids: string[] = []) => ids.some((id) => !lockedPois.includes(id))
  return [
    ...(open(concierge.prefer_poi_ids) ? [t('ask.wanted')] : []),
    ...(open(concierge.excluded_poi_ids) ? [t('ask.leftOut')] : []),
    ...(taste.companions ? [name('ai', taste.companions)] : []),
    ...list(t('planner.vibe'), 'kk', taste.vibe),
    ...list(t('planner.avoid'), 'ngai', taste.avoid),
    ...(taste.vegetarian ? [t('planner.vegetarian')] : []),
    ...(taste.identity ? [name('la', taste.identity)] : []),
    ...(taste.pace === 'vua' ? [] : [`${t('planner.pace')}: ${t(`planner.pace.${taste.pace}`)}`]),
    ...(concierge.require_wheelchair ? [t('planner.wheelchair')] : []),
  ]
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

const PLANNER_INTERESTS = ['food', 'coffee', 'handicraft', 'culture', 'nature', 'sightseeing', 'entertainment', 'shopping', 'relaxation']
/** A taste trip stores its likes and an older chat trip Vietnamese names. The kinds of place are those of INTEREST_GROUP in the API. */
const INTEREST_OF: Record<string, string> = {
  an_uong: 'food', ca_phe: 'coffee', nhau: 'entertainment', bar_nhac: 'entertainment', vui_choi: 'entertainment', the_thao: 'entertainment',
  lich_su: 'culture', nghe_thuat: 'culture', tam_linh: 'culture', thien_nhien: 'nature', chup_anh: 'sightseeing', mua_sam: 'shopping',
  'thủ_công': 'handicraft', 'ẩm_thực': 'food', 'văn_hóa': 'culture', 'thư_giãn': 'relaxation',
}

/** A saved trip's interests in the older planner's terms. A code it does not know is dropped, never shown. */
export const plannerInterests = (saved: string[]): string[] =>
  [...new Set(saved.map((code) => INTEREST_OF[code] ?? code))].filter((interest) => PLANNER_INTERESTS.includes(interest))

const CHAT_INTENTS = ['thủ_công', 'ẩm_thực', 'văn_hóa', 'thư_giãn']
/** Interests as the older chat takes them: always these four names, adding up to 1. Null when none of them fits. */
export function chatWeights(saved: string[]): Record<string, number> | null {
  const weights = Object.fromEntries(CHAT_INTENTS.map((name) => [name, 0]))
  for (const interest of plannerInterests(saved)) {
    const name = interest === 'nature' ? 'thư_giãn' : interest === 'coffee' ? 'ẩm_thực' : CHAT_INTENTS.find((item) => INTEREST_OF[item] === interest)
    if (name) weights[name] += 1
  }
  const total = Object.values(weights).reduce((sum, weight) => sum + weight, 0)
  return total ? Object.fromEntries(Object.entries(weights).map(([name, weight]) => [name, weight / total])) : null
}

/** The older chat's API wants four weights even when nothing was chosen. Even weights are its way to say so. */
export const sentWeights = (weights: Record<string, number>): Record<string, number> =>
  Object.values(weights).some((weight) => weight > 0) ? weights : Object.fromEntries(CHAT_INTENTS.map((name) => [name, 1 / CHAT_INTENTS.length]))

/** The traveler's own choices: even weights are none, so they are neither shown nor stored. */
export const chosenWeights = (weights: Record<string, number>): Record<string, number> =>
  CHAT_INTENTS.every((name) => weights[name] === 1 / CHAT_INTENTS.length) ? {} : weights

/** The chat's first words about a saved trip. A trip planned without interests has none to speak of. */
export function savedTripIntro(
  { origin_label: from, destination_label: to }: { origin_label?: string | null; destination_label?: string | null },
  hasInterests: boolean,
  locale: 'vi' | 'en',
): string {
  return locale === 'en'
    ? `I opened your saved itinerary, starting from ${from || 'the starting point'}${to ? ` to ${to}` : ''}. The current stops, time, group size, ${hasInterests ? 'budget, and interests' : 'and budget'} are ready. What would you like to add, remove or change? I will recheck times, budget and route.`
    : `Mình đã mở lịch trình đã lưu, xuất phát từ ${from || 'điểm xuất phát'}${to ? ` đến ${to}` : ''}. Các điểm dừng, thời gian, số người${hasInterests ? ', ngân sách và sở thích' : ' và ngân sách'} đã sẵn sàng. Bạn muốn thêm, bỏ hay đổi điểm nào? Mình sẽ tính lại giờ, ngân sách và đường đi.`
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
  /** The class chosen before: it goes before another one of the same name. */
  experienceIds?: string[]
  stops?: Stop[]
  pois?: Poi[]
}

// Resolve on every preview. A numbered Chat place ID is never an inventory ID.
export async function resolveClassSlot(
  { visit, start, end, group, budget, locale, slotIds, experienceIds = [], stops = [], pois = [] }: ClassQuery,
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
  const found = activities.flatMap(activity => {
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
  const same = found.filter((item) => experienceIds.includes(item.experience_id))
  const matches = same.length ? same : found
  if (matches.length !== 1) throw unavailable()
  return matches[0]
}
