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
