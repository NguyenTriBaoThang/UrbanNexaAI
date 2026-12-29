import type { Itinerary, Place } from '../../api/trips'

const WEEKDAYS = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat']  // theo Date.getUTCDay(), khoá giống server
type Locale = 'vi' | 'en'

/** "08:00 đến 11:00, 17:00 đến 22:00"; null = mở cả ngày. */
function span(hours: string[], locale: Locale): string | null {
  if (hours[0] === '00:00' && (hours[1] === '24:00' || hours[1] === '23:59')) return null
  const windows = []
  for (let i = 0; i + 1 < hours.length; i += 2) windows.push(`${hours[i]} ${locale === 'en' ? 'to' : 'đến'} ${hours[i + 1]}`)
  return windows.join(', ')
}

/** Dòng giờ mở của một chỗ; null = không đủ dữ kiện, ẩn dòng. */
export function openToday(hours: Place['open_hours'], date: string | null, locale: Locale = 'vi', known?: boolean): string | null {
  const en = locale === 'en'
  if (known === false) return en ? 'Hours unknown, ask the place first' : 'Chưa rõ giờ, nên hỏi quán trước'
  if (!hours) return null
  const allDay = en ? 'Open all day' : 'Mở cả ngày'
  if (Object.keys(hours).length === 0) return allDay
  if (date) {
    const today = hours[WEEKDAYS[new Date(date + 'T00:00:00Z').getUTCDay()]]
    if (today === undefined) return null
    if (today === null) return en ? 'Closed that day' : 'Hôm đó đóng cửa'
    const text = span(today, locale)
    return text ? `${en ? 'Open' : 'Mở'} ${text}` : allDay
  }
  const all = WEEKDAYS.map((day) => hours[day])
  const first = all[0]
  if (!first || all.some((other) => String(other) !== String(first))) return null
  const text = span(first, locale)
  return text ? `${en ? 'Open' : 'Mở'} ${text}` : allDay
}

const KINDS: Record<string, Record<Locale, string>> = {
  cafe: { vi: 'Cà phê', en: 'Café' },
  'an-uong': { vi: 'Ăn uống', en: 'Food' },
  'tham-quan': { vi: 'Tham quan', en: 'Sightseeing' },
  'cho-o': { vi: 'Chỗ ở', en: 'Stay' },
  'giai-tri': { vi: 'Giải trí', en: 'Entertainment' },
}
export const kindName = (kind: string, locale: Locale = 'vi') => KINDS[kind]?.[locale] ?? (locale === 'en' ? 'Place' : 'Địa điểm')

export const starsText = ({ details }: Pick<Place, 'details'>, locale: Locale): string =>
  details?.stars ? `${details.stars} ${locale === 'vi' ? 'sao' : details.stars === 1 ? 'star' : 'stars'}` : ''

/** The place to stay, when the trip has one. */
export const stayOf = (it: Itinerary | null, places: Record<string, Place>): Place | undefined =>
  it?.stay_place_id == null ? undefined : places[it.stay_place_id]

export type Selected = { day: number; stop: number } | 'stay' | null

export function selectedPlace(it: Itinerary | null, sel: Selected): number | null {
  if (!it || sel == null) return null
  if (sel === 'stay') return it.stay_place_id
  return it.days[sel.day]?.stops[sel.stop]?.place_id ?? null
}

export const tourStops = (it: Itinerary) =>
  it.days.flatMap((d, day) => d.stops.map((_, stop) => ({ day, stop })))

/** The stop before or after the chosen one, across days. With none chosen it is the first stop of `day`. */
export function nextStop(stops: { day: number; stop: number }[], selected: Selected, step: 1 | -1, day = 0): { day: number; stop: number } | null {
  if (!selected || selected === 'stay') return (step > 0 && stops.find((item) => item.day === day)) || null
  const at = stops.findIndex((item) => item.day === selected.day && item.stop === selected.stop)
  return at < 0 ? null : stops[at + step] ?? null
}
