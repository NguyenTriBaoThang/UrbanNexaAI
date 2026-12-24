import type { Itinerary, Place } from '../../api/trips'

const WEEKDAYS = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat']  // theo Date.getUTCDay(), khoá giống server
const span = (h: [string, string]) => (h[0] === '00:00' && h[1] === '24:00' ? null : `${h[0]}–${h[1]}`)

/** Dòng giờ mở cho popup; null = không đủ dữ kiện, ẩn dòng. */
export function openToday(hours: Place['open_hours'], date: string | null): string | null {
  if (!hours) return null
  if (Object.keys(hours).length === 0) return 'Mở cả ngày'
  if (date) {
    const h = hours[WEEKDAYS[new Date(date + 'T00:00:00Z').getUTCDay()]]
    if (h === undefined) return null
    if (h === null) return 'Hôm nay đóng cửa'
    const s = span(h)
    return s ? `Mở hôm nay ${s}` : 'Mở cả ngày'
  }
  const all = WEEKDAYS.map((d) => hours[d])
  const first = all[0]
  if (!first || all.some((h) => !h || h[0] !== first[0] || h[1] !== first[1])) return null
  const s = span(first)
  return s ? `Mở ${s}` : 'Mở cả ngày'
}

const KINDS: Record<string, { label: string }> = {
  cafe: { label: 'Cafe' },
  'an-uong': { label: 'Ăn uống' },
  'tham-quan': { label: 'Tham quan' },
  'cho-o': { label: 'Chỗ ở' },
  'giai-tri': { label: 'Giải trí' },
}
const OTHER = { label: 'Địa điểm' }
export const kindStyle = (kind: string) => KINDS[kind] ?? OTHER

export type Selected = { day: number; stop: number } | 'stay' | null

export function selectedPlace(it: Itinerary | null, sel: Selected): number | null {
  if (!it || sel == null) return null
  if (sel === 'stay') return it.stay_place_id
  return it.days[sel.day]?.stops[sel.stop]?.place_id ?? null
}

export const tourStops = (it: Itinerary) =>
  it.days.flatMap((d, day) => d.stops.map((_, stop) => ({ day, stop })))
