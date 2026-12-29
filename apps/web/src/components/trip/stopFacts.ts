/** What a saved trip says about prices and trust. No React or DOM here, so the node test can load it. */
import type { ItineraryProposalStop, ItineraryStop, StopReason, TripCost } from '../../types'

type Locale = 'vi' | 'en'

export type StopFacts = {
  cost_basis: 'listed' | 'free' | 'level' | 'unknown'
  price_level?: string | null
  /** For the whole group; null when nobody knows. */
  cost_vnd: number | null
  trust: 'verified' | 'recheck' | 'community' | 'simulated'
  people_count?: number | null
}

const LEVELS: Record<string, Record<Locale, string> & { above: number }> = {
  binh_dan: { above: 0, vi: 'Bình dân, khoảng dưới 60 nghìn/người', en: 'Budget, under about 60,000 VND per person' },
  vua: { above: 60_000, vi: 'Vừa phải, khoảng 60 đến 300 nghìn/người', en: 'Mid-range, about 60,000 to 300,000 VND per person' },
  thoai_mai: { above: 300_000, vi: 'Thoải mái, khoảng trên 300 nghìn/người', en: 'Upscale, over about 300,000 VND per person' },
}

export const moneyText = (vnd: number, locale: Locale): string =>
  locale === 'en' ? `${vnd.toLocaleString('en-US')} VND` : `${vnd.toLocaleString('vi-VN')}đ`

export function priceText(stop: Omit<StopFacts, 'trust' | 'people_count'>, groupSize: number, locale: Locale): string {
  const { cost_basis: basis, cost_vnd: cost } = stop
  const level = basis === 'level' && LEVELS[stop.price_level ?? '']
  if (level) {
    const each = cost ? Math.round(cost / groupSize) : null
    if (each == null || each > level.above) return level[locale]
    // Drinks and snacks are reckoned below the usual range of their level, so name the amount that was counted.
    return `${level[locale].split(',')[0]}, ${locale === 'en' ? 'about' : 'khoảng'} ${moneyText(each, locale)}${locale === 'en' ? ' per person' : '/người'}`
  }
  // A time slot saved before the basis was recorded is "listed" even when it is free.
  if (basis === 'free' || (basis === 'listed' && cost === 0)) return locale === 'en' ? 'Free' : 'Miễn phí'
  if (basis !== 'listed' || cost == null) return locale === 'en' ? 'Price unknown' : 'Chưa rõ giá'
  return `${moneyText(Math.round(cost / groupSize), locale)}${locale === 'en' ? ' per person' : '/người'}`
}

/** The admission price an approved source states for a place; null when there is none. */
export const ticketText = (vnd: number | null | undefined, locale: Locale): string | null =>
  vnd == null ? null : priceText({ cost_basis: 'listed', cost_vnd: vnd }, 1, locale)

/** Multi-day trips. Their prices are unchecked, and their API sends 0 for a price nobody knows, never for free. */
export const referenceNote = (locale: Locale): string => locale === 'en' ? 'reference price, not checked' : 'giá tham khảo, chưa kiểm'

export const referenceHeading = (locale: Locale): string => locale === 'en' ? 'Reference price, not checked' : 'Giá tham khảo, chưa kiểm'

/** `note` is off inside a table that says it once at its head. */
export function referencePrice(vnd: number, kind: string, locale: Locale, note = true): string {
  const en = locale === 'en'
  if (!vnd) return kind === 'tham-quan' ? (en ? 'Ticket price unknown' : 'Chưa rõ giá vé') : (en ? 'Price unknown' : 'Chưa rõ giá')
  return note ? `${moneyText(vnd, locale)} (${referenceNote(locale)})` : moneyText(vnd, locale)
}

const priced = (stop: { est_cost: number; cost_basis?: string | null }) => stop.est_cost > 0 || stop.cost_basis === 'free'

/** What a stop costs the group. Trips saved before the basis was recorded hold unchecked prices. */
export function stopPrice(stop: { est_cost: number; cost_basis?: string | null }, kind: string, locale: Locale): string {
  if (stop.cost_basis === 'free') return locale === 'en' ? 'Free' : 'Miễn phí'
  if (!stop.est_cost || !stop.cost_basis) return referencePrice(stop.est_cost, kind, locale, false)
  return stop.cost_basis === 'level' ? `${locale === 'en' ? 'about' : 'khoảng'} ${moneyText(stop.est_cost, locale)}` : moneyText(stop.est_cost, locale)
}

type Priced = { price: number; price_basis?: string | null }

/** What a room costs for a night. `note` says that nobody has asked the hotel, and is off where that is already said. */
export function roomPrice(stay: Priced, locale: Locale, note = true): string {
  const en = locale === 'en'
  if (!stay.price) return en ? 'Price unknown' : 'Chưa rõ giá'
  const price = `${stay.price_basis === 'level' ? (en ? 'about ' : 'khoảng ') : ''}${moneyText(stay.price, locale)}${en ? ' per room per night' : '/phòng/đêm'}`
  return note ? `${en ? 'Reference price' : 'Giá tham khảo'} ${price}` : price
}

/** The nights and rooms of a trip, two people to a room as the API counts them, and what they come to. A trip of one day has no night. */
export function stayText(stay: Priced, days: number, travelers: number | null, locale: Locale): { rooms: string; total: string } {
  const en = locale === 'en'
  const nights = days - 1
  if (nights < 1) return { rooms: '', total: '' }
  const slept = en ? `${nights} ${nights === 1 ? 'night' : 'nights'}` : `${nights} đêm`
  if (!travelers) return { rooms: slept, total: '' }
  const rooms = Math.ceil(travelers / 2)
  const sum = `${stay.price_basis === 'level' ? (en ? 'about ' : 'khoảng ') : ''}${moneyText(stay.price * rooms * nights, locale)}`
  return {
    rooms: `${slept}, ${rooms} ${en ? `${rooms === 1 ? 'room' : 'rooms'} for ${travelers} ${travelers === 1 ? 'person' : 'people'}` : `phòng cho ${travelers} người`}`,
    total: stay.price ? (en ? `Rooms for the whole trip: ${sum}` : `Tiền phòng cả chuyến: ${sum}`) : '',
  }
}

type PricedTrip = { stay_place_id: number | null; days: { stops: { est_cost: number; cost_basis?: string | null }[] }[] }
/** The stay that is paid for. One day holds no night. */
const paidStay = <T,>(trip: PricedTrip, places: Record<string, T>): T | undefined =>
  trip.days.length > 1 && trip.stay_place_id != null ? places[trip.stay_place_id] : undefined

/** Trips saved before the basis was recorded hold prices nobody checked. */
export function unchecked(trip: PricedTrip, places: Record<string, Priced>): boolean {
  const stay = paidStay(trip, places)
  return Boolean(stay?.price && !stay.price_basis) || trip.days.some((day) => day.stops.some((stop) => stop.est_cost > 0 && !stop.cost_basis))
}

/** For totalText: the trip total, and how many stops and stays it has no price for. */
export function multiDayTotal(
  trip: PricedTrip & { total_cost: number },
  places: Record<string, { price: number }>,
) {
  const stops = trip.days.flatMap((day) => day.stops)
  const unknown = stops.filter((stop) => !priced(stop)).length
    + (paidStay(trip, places)?.price === 0 ? 1 : 0)
  // A total of 0 holds no known price at all, so it must not read as free, unless every stop is known to be.
  return { vnd: trip.total_cost, estimated: true, unknown: trip.total_cost || stops.length ? unknown : 1 }
}

type PricedDays = { days: { stops: { place_id: number; est_cost: number; cost_basis?: string | null }[] }[] }

/** False when a stop that was swapped in or out has no price, so the cost change cannot be told. */
export function deltaKnown(before: PricedDays, after: PricedDays): boolean {
  const stops = (trip: PricedDays) => trip.days.flatMap((day) => day.stops)
  // Counted, not just looked up: the place swapped in may already be on another day.
  const swapped = (from: PricedDays, to: PricedDays) => {
    const left = stops(to).map((stop) => stop.place_id)
    return stops(from).filter((stop) => {
      const at = left.indexOf(stop.place_id)
      if (at >= 0) left.splice(at, 1)
      return at < 0
    })
  }
  return [...swapped(before, after), ...swapped(after, before)].every(priced)
}

export function trustText(stop: Pick<StopFacts, 'trust' | 'people_count'>, locale: Locale): string {
  const en = locale === 'en'
  if (stop.trust === 'verified') return en ? 'Verified' : 'Đã xác minh'
  if (stop.trust === 'simulated') return en ? 'Sample data' : 'Dữ liệu mẫu'
  // A community place whose stories were withdrawn has nobody left to count.
  if (stop.trust === 'community' && stop.people_count === 0) return en ? 'On the open map, no stories yet' : 'Theo bản đồ mở, chưa có người kể'
  if (stop.trust === 'recheck' || !stop.people_count) return en ? 'Needs rechecking' : 'Cần kiểm lại'
  if (!en) return `Có ${stop.people_count} người kể`
  return stop.people_count === 1 ? '1 person told us about it' : `${stop.people_count} people told us about it`
}

/** Empty when there is no reason. */
export const reasonsText = (reasons: StopReason[] | undefined, locale: Locale): string =>
  reasons?.length ? `${locale === 'en' ? 'Why it fits' : 'Hợp vì'}: ${reasons.map((reason) => reason[locale]).join('. ')}` : ''

export const cautionText = (caution: StopReason | null | undefined, locale: Locale): string =>
  caution ? `${locale === 'en' ? 'Note' : 'Lưu ý'}: ${caution[locale]}` : ''

const TRUST_COUNTS: Record<StopFacts['trust'], Record<Locale, string>> = {
  verified: { vi: 'đã xác minh', en: 'verified' },
  community: { vi: 'có người kể', en: 'with visitor stories' },
  recheck: { vi: 'cần kiểm lại', en: 'to recheck' },
  simulated: { vi: 'dữ liệu mẫu', en: 'sample data' },
}

/** How many stops carry each trust label, for example "1 đã xác minh, 3 có người kể". Counts as trustText labels. */
export function trustCounts(stops: Pick<StopFacts, 'trust' | 'people_count'>[], locale: Locale): string {
  const labels = stops.map((stop) => stop.trust === 'community' && !stop.people_count ? 'recheck' : stop.trust)
  return (Object.keys(TRUST_COUNTS) as StopFacts['trust'][])
    .map((trust) => [labels.filter((label) => label === trust).length, TRUST_COUNTS[trust][locale]] as const)
    .filter(([count]) => count > 0).map((pair) => pair.join(' ')).join(', ')
}

/** To the nearest thousand, never down to nothing. */
export const roundVnd = (vnd: number): number => vnd > 0 ? Math.max(1000, Math.round(vnd / 1000) * 1000) : vnd

const MODES: Record<string, Record<Locale, string>> = {
  walk: { vi: 'Đi bộ', en: 'Walk' }, 'xe-may': { vi: 'Xe máy', en: 'Motorbike' }, 'o-to': { vi: 'Ô tô', en: 'Car' }, grab: { vi: 'Gọi xe', en: 'Ride-hailing' },
}

/** "Xe máy 3,6 km, khoảng 9 phút, 7.000đ": rounded, because the road and the traffic are estimates. */
export function legText(leg: { mode: string; distance_km: number; duration_min: number; cost: number; measured?: boolean | null }, locale: Locale): string {
  const en = locale === 'en'
  return [`${MODES[leg.mode]?.[locale] ?? leg.mode} ${leg.distance_km.toLocaleString(en ? 'en-US' : 'vi-VN', { maximumFractionDigits: 1 })} km`,
    `${en ? 'about' : 'khoảng'} ${leg.duration_min} ${en ? 'min' : 'phút'}`, ...(leg.cost > 0 ? [moneyText(roundVnd(leg.cost), locale)] : []),
    ...(leg.measured === false ? [en ? 'estimated, no road data yet' : 'ước tính vì chưa lấy được đường đi'] : [])].join(', ')
}

const minutesOf = (clock: string) => Number(clock.slice(0, 2)) * 60 + Number(clock.slice(3))

/** An hour or more with nothing planned between two stops, in quarters of an hour. Null when there is less. */
export function freeText(stop: { start_time: string; duration_min: number }, next: { start_time: string }, travel: number, locale: Locale): string | null {
  const free = Math.floor((minutesOf(next.start_time) - minutesOf(stop.start_time) - stop.duration_min - travel) / 15) * 15
  if (free < 60) return null
  const [hours, rest] = [Math.floor(free / 60), free % 60]
  return locale === 'en' ? `about ${hours} h${rest ? ` ${rest} min` : ''} free` : `trống khoảng ${hours} giờ${rest ? ` ${rest} phút` : ''}`
}

export const leftOutText = (unknown: number, locale: Locale): string => locale === 'en'
  ? `not including ${unknown} ${unknown === 1 ? 'stop with an unknown price' : 'stops with unknown prices'}`
  : `chưa gồm ${unknown} điểm chưa rõ giá`

/** Starts in lower case: it follows a label or a date. */
export function totalText(total: { vnd: number; estimated: boolean; unknown: number }, locale: Locale): string {
  const { unknown } = total
  // An estimate that names the last dong would claim more than anybody knows.
  const vnd = total.estimated ? roundVnd(total.vnd) : total.vnd
  const en = locale === 'en'
  if (vnd === 0) return unknown > 0 ? (en ? 'price unknown' : 'chưa rõ giá') : (en ? 'free' : 'miễn phí')
  const sum = `${total.estimated ? (en ? 'estimated ' : 'ước tính ') : ''}${moneyText(vnd, locale)} ${en ? 'for the group' : 'cả nhóm'}`
  return unknown === 0 ? sum : `${sum}, ${leftOutText(unknown, locale)}`
}

export const tripTotal = (trip: TripCost, locale: Locale): string =>
  totalText({ vnd: trip.estimated_cost_vnd, estimated: trip.cost_estimated, unknown: trip.unknown_price_count }, locale)

type OwnerNotes = Pick<ItineraryStop, 'id' | 'taste_reasons' | 'taste_caution' | 'diet_note'> & { poi: { id: string } }

/** The stops everyone sees, with the owner's notes still on the page for each stop that is at the same place. */
export const keepOwnerNotes = <T extends OwnerNotes>(next: T[], current: T[]): T[] => next.map((stop) => {
  const old = current.find((item) => item.id === stop.id && item.poi.id === stop.poi.id)
  return old ? { ...stop, taste_reasons: old.taste_reasons, taste_caution: old.taste_caution, diet_note: old.diet_note } : stop
})

/** The planner and the chat cannot change a trip that has no bookable session: they answer that nothing fits. */
export const onlyFreeVisits = (stops: Pick<ItineraryStop, 'slot_id'>[]): boolean => stops.length > 0 && stops.every((stop) => !stop.slot_id)

/** How a shared edit names a stop: a time slot by its slot, a free visit by the stop itself. */
export const proposalStop = (stop: Pick<ItineraryStop, 'id' | 'experience_id' | 'slot_id'>): ItineraryProposalStop =>
  stop.experience_id && stop.slot_id ? { experience_id: stop.experience_id, slot_id: stop.slot_id } : { stop_id: stop.id }

export const proposalKey = (stop: ItineraryProposalStop): string =>
  'stop_id' in stop ? stop.stop_id : `${stop.experience_id}:${stop.slot_id}`
