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

const monthText = (month?: string | null): string => month?.split('-').reverse().join('/') ?? ''
const dayText = (day?: string | null): string => day?.split('-').reverse().join('/') ?? ''

/** "Có 42 người kể, mới nhất 12/2026"; empty when nobody has told anything. */
export function toldBy({ details }: Pick<Place, 'details'>, locale: Locale): string {
  const people = details?.people
  if (!people) return ''
  const month = monthText(details.month)
  return locale === 'en' ? `${people} ${people === 1 ? 'person' : 'people'} told us about it${month && `, latest ${month}`}`
    : `${people} người đã tới kể lại${month && `, mới nhất ${month}`}`
}

export type Reference = { term: string; text: string; url: string | null }

/** Where each fact about a place can be checked. Only web pages are linked: a saved trip may hold anything. */
export function references({ details, trust }: Pick<Place, 'details' | 'trust'>, locale: Locale): Reference[] {
  const en = locale === 'en'
  const { position, hours_from, sources, links, website, price_source, price_seen_on, photos } = details ?? {}
  const seen = (day?: string | null) => day ? `, ${en ? 'seen' : 'xem ngày'} ${dayText(day)}` : ''
  const osm = position?.source === 'osm'
  const map = !position ? null : osm
    ? { text: 'OpenStreetMap', url: /^(node|way|relation)\/\d+$/.test(position.ref) ? `https://www.openstreetmap.org/${position.ref}` : 'https://www.openstreetmap.org/copyright' }
    : { text: 'Overture Maps', url: 'https://overturemaps.org' }
  const pages = photos?.filter((photo, i) => onWeb(photo.source_url) && photos.findIndex((other) => other.source_url === photo.source_url) === i) ?? []
  const all: (Reference | null | false)[] = [
    toldBy({ details }, locale) !== '' && { term: en ? 'Stories' : 'Lời kể', text: en ? `summarised by UrbanNexaAI from ${details!.people} ${details!.people === 1 ? 'visitor' : 'visitors'}, no names given` : `UrbanNexaAI tổng hợp từ ${details!.people} người đã tới, không nêu tên`, url: null },
    ...(sources ?? []).filter(({ url }) => onWeb(url)).map(({ url, label, seen_on }) => ({ term: en ? 'Official page' : 'Trang chính thức', text: `${label || hostOf(url)}${seen(seen_on)}`, url })),
    ...(links ?? []).filter(({ url }) => onWeb(url)).map(({ url, label, seen_on }) => ({ term: en ? 'Read more' : 'Đọc thêm', text: `${label}${seen(seen_on)}`, url })),
    onWeb(website) && { term: en ? 'Hotel website' : 'Trang của khách sạn', text: hostOf(website), url: website },
    onWeb(price_source) && { term: en ? 'Room price' : 'Giá phòng', text: `${hostOf(price_source)}${seen(price_seen_on)}`, url: price_source },
    map && { term: hours_from === 'map' ? (en ? 'Position and hours' : 'Vị trí và giờ mở cửa') : (en ? 'Position' : 'Vị trí'), ...map },
    ...pages.map(({ source_url, credit, license, sample }) => ({ term: sample ? (en ? 'Sample photo' : 'Ảnh minh họa') : (en ? 'Photo' : 'Ảnh'), text: [credit, license].filter(Boolean).join(', ') || hostOf(source_url!), url: source_url })),
  ]
  const found = all.filter((item) => item !== null && item !== false)
  // Trips saved before the sources were kept still say what their facts rest on.
  return position || !trust ? found : [{ term: en ? 'Information' : 'Thông tin', text: trust[locale], url: null }, ...found]
}

const onWeb = (url?: string | null): url is string => /^https?:\/\//i.test(url ?? '')

function hostOf(url: string): string {
  try { return new URL(url).hostname.replace(/^www\./, '') } catch { return url }
}
