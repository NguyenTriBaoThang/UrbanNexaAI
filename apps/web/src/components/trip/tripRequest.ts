/** What the one-day planner asks the API for. No React or DOM here, so the node test can load it. */
import type { GeoPoint, SlotLock, StructuredTripRequest, TripTaste } from '../../api/m3m5'
import { insightGroups } from '../../insightLabels'
import type { TripDraft } from '../../journey'

export type Point = Pick<GeoPoint, 'latitude' | 'longitude' | 'label'>

/** The same point as DEFAULT_CENTER in the API's chat, so both plan from one place. */
const CITY_CENTER: Point = { latitude: 10.7769, longitude: 106.7009, label: 'Trung tâm Quận 1' }

const codes = (group: string) => insightGroups.find((item) => item.id === group)!.labels.map((label) => label.id.split(':')[1])
/** Every answer the API accepts. It refuses the whole request when it meets another code. */
export const tasteOptions = {
  companions: codes('ai'),
  likes: [...codes('gu'), 'handicraft', 'relaxation'],
  identity: codes('la'),
  vibe: codes('kk'),
  avoid: codes('ngai'),
  pace: ['thong_tha', 'vua', 'day'] as const,
}

export const emptyTaste: TripTaste = { companions: null, likes: [], identity: null, vibe: [], avoid: [], vegetarian: false, pace: 'vua' }

/** A taste from browser storage, without anything this version does not know. */
export function readTaste(value: unknown): TripTaste {
  const saved = (typeof value === 'object' && value ? value : {}) as Record<string, unknown>
  const one = (key: 'companions' | 'identity') => tasteOptions[key].find((code) => code === saved[key]) ?? null
  const many = (key: 'likes' | 'vibe' | 'avoid') =>
    Array.isArray(saved[key]) ? [...new Set(saved[key] as string[])].filter((code) => tasteOptions[key].includes(code)) : []
  return {
    companions: one('companions'), likes: many('likes'), identity: one('identity'), vibe: many('vibe'), avoid: many('avoid'),
    vegetarian: saved.vegetarian === true,
    pace: tasteOptions.pace.find((pace) => pace === saved.pace) ?? emptyTaste.pace,
  }
}

/** The five plans cover one new day. Longer trips, saved trips and trips from the chat stay with the older planner. */
export const usesTop5 = ({ days, editing, fromChat }: { days: number; editing: boolean; fromChat: boolean }): boolean =>
  days === 1 && !editing && !fromChat

/** The way out of a chat trip: a new one-day trip on the same date, for the same group, budget and taste. The transport stays
 * because the form has already checked it against what the router supports. */
export const leaveChat = (trip: TripDraft, fresh: TripDraft): TripDraft => ({
  ...fresh, date: trip.date || fresh.date, groupSize: trip.groupSize, budget: trip.budget, taste: trip.taste, transport: trip.transport,
})

export type PlaceList = 'loading' | 'ready' | 'failed' | 'retrying'

/** The text that tells why the places in a draft cannot be planned now, or null. A one-day request needs only the ids of the picks,
 * but a start or end point needs its place, or the trip would quietly start from the city center. */
export function placesProblem({ list, oneDay, picks, pointMissing }: { list: PlaceList; oneDay: boolean; picks: boolean; pointMissing: boolean }) {
  if (list === 'ready') return pointMissing ? 'planner.pointGone' : null
  if (!pointMissing && (oneDay || !picks)) return null
  if (list !== 'failed') return 'planner.placesLoading'
  return pointMissing ? 'planner.pointNeedsList' : 'planner.picksNeedList'
}

export const vietnamDay = (iso: string) => new Date(Date.parse(iso) + 7 * 3600000).toISOString().slice(0, 10)

// A resolved address in the form has coordinates only. Keep the catalog
// identity (and entrance) while it still refers to the point chosen in Chat.
function withCatalogPoint(point: Point | null, known?: GeoPoint): GeoPoint | null {
  if (point && known?.latitude === point.latitude && known.longitude === point.longitude) return known
  return point
}

/** One day's request. How many stops to make and how to weigh the likes is the server's decision. */
export function buildTripRequest(draft: TripDraft, origin: Point | null, destination: Point | null, locks: SlotLock[] = []): StructuredTripRequest {
  const start = withCatalogPoint(origin, draft.concierge?.origin) ?? CITY_CENTER
  // What the chat knew and the form does not show, such as the places left out. The form's own answers win.
  const { intent_weights: weights, excluded_poi_ids: excluded, ...fromChat } = draft.concierge ?? {}
  return {
    ...fromChat,
    ...(draft.concierge?.activity_roles ? {
      activity_roles: draft.concierge.activity_roles.filter(role =>
        draft.taste.likes.includes(role === 'trien_lam' ? 'nghe_thuat' : 'an_uong')),
    } : {}),
    // A rain preference was evaluated against the forecast for the original day.
    ...(draft.concierge?.prefer_indoor && vietnamDay(draft.concierge.start_at) !== draft.date ? { prefer_indoor: false } : {}),
    ...(weights && !draft.taste.likes.length ? { intent_weights: weights } : {}),
    ...(excluded ? { excluded_poi_ids: excluded.filter((id) => !draft.lockedPois.includes(id)) } : {}),
    ...(locks.length || draft.concierge ? { locked_slots: locks } : {}),
    origin: start,
    destination: withCatalogPoint(destination, draft.concierge?.destination) ?? start,
    start_at: `${draft.date}T${draft.startTime}:00+07:00`,
    end_at: `${draft.date}T${draft.endTime}:00+07:00`,
    group_size: draft.groupSize,
    budget_vnd: draft.budget,
    travel_mode: draft.transport as StructuredTripRequest['travel_mode'],
    taste: draft.taste,
    must_visit_poi_ids: draft.lockedPois,
    must_visit_experience_ids: draft.selected.map((item) => item.id),
    buffer_min: draft.concierge?.buffer_min ?? 5,
  }
}

/** Why no plan fits, and what to loosen. The first pattern that matches a code speaks for it. */
const NO_PLAN: [RegExp, vi: string, en: string][] = [
  [/BUDGET/, 'Chi phí vượt ngân sách. Hãy tăng ngân sách hoặc bớt điểm muốn ghé.', 'The cost is over your budget. Raise the budget or remove a place you picked.'],
  [/DEADLINE/, 'Không đủ thời gian để đi rồi về đúng giờ. Hãy chọn giờ kết thúc muộn hơn.', 'There is not enough time to go and be back on time. Choose a later end time.'],
  [/MEAL/, 'Các bữa ăn bị xếp quá sát nhau. Hãy chọn khung giờ dài hơn hoặc bớt quán ăn muốn ghé.', 'The meals would be too close together. Choose a longer time window or remove a restaurant you picked.'],
  [/OPENING_HOURS/, 'Có điểm không mở cửa trong khung giờ này. Hãy đổi giờ hoặc đổi ngày.', 'Some places are closed in this time window. Change the time or the date.'],
  [/SUGGESTED_HOURS/, 'Khung giờ này không hợp với các điểm tìm được. Hãy đổi giờ hoặc nới khung giờ.', 'This time window does not suit the places found. Change it or make it longer.'],
  [/MUST_VISIT/, 'Có điểm bạn chọn chưa xếp được vào ngày này. Hãy bỏ bớt điểm muốn ghé.', 'A place you picked cannot be scheduled on this day. Remove some of your places.'],
  [/SLOT/, 'Ca đặt chỗ không đủ chỗ hoặc không kịp giờ. Hãy đổi ngày, đổi giờ hoặc giảm số người.', 'A session has too few seats or starts too early to reach. Change the date, the time or the group size.'],
  [/ROUTE|ENTRANCE/, 'Không tìm được đường đi giữa các điểm. Hãy thử phương tiện khác.', 'No route was found between the places. Try another way to travel.'],
  [/NO_CANDIDATE/, 'Chưa có điểm nào phù hợp quanh điểm xuất phát. Hãy đổi điểm xuất phát hoặc bớt điều kiện.', 'No suitable place was found near your start point. Change it or remove a condition.'],
]

/** The API lists its codes by how often they stopped a plan, so the first two say enough. */
export function noPlanReasons(reasonCodes: string[], locale: 'vi' | 'en'): string[] {
  const text = locale === 'en' ? 2 : 1
  const found = reasonCodes.map((code) => NO_PLAN.find(([pattern]) => pattern.test(code))?.[text]).filter((reason) => reason !== undefined)
  if (found.length > 0) return [...new Set(found)].slice(0, 2)
  return [locale === 'en' ? 'Try a wider time window, a larger budget or fewer conditions.' : 'Hãy thử khung giờ rộng hơn, tăng ngân sách hoặc bớt điều kiện.']
}
