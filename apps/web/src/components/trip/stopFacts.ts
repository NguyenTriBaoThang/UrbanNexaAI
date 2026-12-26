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

const LEVELS: Record<string, Record<Locale, string>> = {
  binh_dan: { vi: 'Bình dân, khoảng dưới 60 nghìn/người', en: 'Budget, under about 60,000 VND per person' },
  vua: { vi: 'Vừa phải, khoảng 60 đến 300 nghìn/người', en: 'Mid-range, about 60,000 to 300,000 VND per person' },
  thoai_mai: { vi: 'Thoải mái, khoảng trên 300 nghìn/người', en: 'Upscale, over about 300,000 VND per person' },
}

export const moneyText = (vnd: number, locale: Locale): string =>
  locale === 'en' ? `${vnd.toLocaleString('en-US')} VND` : `${vnd.toLocaleString('vi-VN')}đ`

export function priceText(stop: Omit<StopFacts, 'trust' | 'people_count'>, groupSize: number, locale: Locale): string {
  const { cost_basis: basis, cost_vnd: cost } = stop
  const level = basis === 'level' && LEVELS[stop.price_level ?? '']
  if (level) return level[locale]
  // A time slot saved before the basis was recorded is "listed" even when it is free.
  if (basis === 'free' || (basis === 'listed' && cost === 0)) return locale === 'en' ? 'Free' : 'Miễn phí'
  if (basis !== 'listed' || cost == null) return locale === 'en' ? 'Price unknown' : 'Chưa rõ giá'
  return `${moneyText(Math.round(cost / groupSize), locale)}${locale === 'en' ? ' per person' : '/người'}`
}

export function trustText(stop: Pick<StopFacts, 'trust' | 'people_count'>, locale: Locale): string {
  const en = locale === 'en'
  if (stop.trust === 'verified') return en ? 'Verified' : 'Đã xác minh'
  if (stop.trust === 'simulated') return en ? 'Sample data' : 'Dữ liệu mẫu'
  // A community place whose stories were withdrawn has nobody left to count.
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

/** Starts in lower case: it follows a label or a date. */
export function totalText(total: { vnd: number; estimated: boolean; unknown: number }, locale: Locale): string {
  const { vnd, unknown } = total
  const en = locale === 'en'
  if (vnd === 0) return unknown > 0 ? (en ? 'price unknown' : 'chưa rõ giá') : (en ? 'free' : 'miễn phí')
  const sum = `${total.estimated ? (en ? 'estimated ' : 'ước tính ') : ''}${moneyText(vnd, locale)} ${en ? 'for the group' : 'cả nhóm'}`
  if (unknown === 0) return sum
  return en
    ? `${sum}, not including ${unknown} ${unknown === 1 ? 'stop with an unknown price' : 'stops with unknown prices'}`
    : `${sum}, chưa gồm ${unknown} điểm chưa rõ giá`
}

export const tripTotal = (trip: TripCost, locale: Locale): string =>
  totalText({ vnd: trip.estimated_cost_vnd, estimated: trip.cost_estimated, unknown: trip.unknown_price_count }, locale)

type OwnerNotes = Pick<ItineraryStop, 'id' | 'taste_reasons' | 'taste_caution' | 'diet_note'> & { poi: { id: string } }

/** The stops everyone sees, with the owner's notes still on the page for each stop that is at the same place. */
export const keepOwnerNotes = <T extends OwnerNotes>(next: T[], current: T[]): T[] => next.map((stop) => {
  const old = current.find((item) => item.id === stop.id && item.poi.id === stop.poi.id)
  return old ? { ...stop, taste_reasons: old.taste_reasons, taste_caution: old.taste_caution, diet_note: old.diet_note } : stop
})

/** How a shared edit names a stop: a time slot by its slot, a free visit by the stop itself. */
export const proposalStop = (stop: Pick<ItineraryStop, 'id' | 'experience_id' | 'slot_id'>): ItineraryProposalStop =>
  stop.experience_id && stop.slot_id ? { experience_id: stop.experience_id, slot_id: stop.slot_id } : { stop_id: stop.id }

export const proposalKey = (stop: ItineraryProposalStop): string =>
  'stop_id' in stop ? stop.stop_id : `${stop.experience_id}:${stop.slot_id}`
