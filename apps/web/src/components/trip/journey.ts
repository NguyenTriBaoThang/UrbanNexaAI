import type { Itinerary, Place, Stop } from '../../api/trips'

export type RoadMode = 'motorcycle' | 'car' | 'walking'
export type Road = { distance_m: number; duration_sec: number; coordinates: [number, number][]; credit: string; by_vehicle: boolean }
export type JourneyLeg = { key: string; day: number; from: Place; to: Place; mode: RoadMode }

const MODES: Record<string, RoadMode> = { walk: 'walking', 'di-bo': 'walking', 'xe-may': 'motorcycle', 'xe-may-rieng': 'motorcycle', grab: 'car', 'o-to': 'car', 'o-to-rieng': 'car' }

/** What the itinerary was timed for: the vehicle of most of its legs. Short walks between stops do not count. */
export function plannedMode(itinerary: Itinerary | null): RoadMode {
  const modes = itinerary?.days.flatMap((day) => day.legs ?? []).map((leg) => MODES[leg.mode]) ?? []
  const cars = modes.filter((mode) => mode === 'car').length
  const bikes = modes.filter((mode) => mode === 'motorcycle').length
  if (cars > bikes) return 'car'
  return bikes || !modes.includes('walking') ? 'motorcycle' : 'walking'
}

/** Every leg between two known places, in travel order. A leg planned on foot stays on foot whatever the vehicle. */
export function journeyLegs(itinerary: Itinerary | null, places: Record<string, Place>, mode: RoadMode): JourneyLeg[] {
  return itinerary?.days.flatMap((day, index) => {
    const stay = itinerary.stay_place_id
    const points = stay == null ? day.stops.map((stop) => stop.place_id) : [stay, ...day.stops.map((stop) => stop.place_id), stay]
    const pairs = day.legs?.length
      ? day.legs.map((leg) => [leg.from_place_id, leg.to_place_id, leg.mode] as const)
      : points.slice(1).map((to, i) => [points[i], to, ''] as const)
    return pairs.flatMap(([a, b, planned]) => {
      const from = a == null ? undefined : places[a], to = b == null ? undefined : places[b]
      if (!from || !to) return []
      const by = MODES[planned] === 'walking' ? 'walking' : mode
      return [{ key: `${by}:${from.id}:${to.id}`, day: index, from, to, mode: by }]
    })
  }) ?? []
}

/** Totals only when every leg has its road: a sum with holes would pass for the whole. */
export function journeyTotal(legs: JourneyLeg[], roads: ReadonlyMap<string, Road | null>): { metres: number; seconds: number } | null {
  let metres = 0, seconds = 0
  for (const { key } of legs) {
    const road = roads.get(key)
    if (!road) return null
    metres += road.distance_m
    seconds += road.duration_sec
  }
  return legs.length ? { metres, seconds } : null
}

export type Spot = { at: [number, number]; done: [number, number][]; heading: number }

/** From progress (0 to 1) to the point on the road, by length and not by number of points; the part already travelled; and the heading in degrees from north. */
export function pathOf(road: [number, number][]): (progress: number) => Spot {
  const shrink = Math.cos(road[0][1] * Math.PI / 180)
  const length = [0]
  for (let i = 1; i < road.length; i++) length.push(length[i - 1] + Math.hypot((road[i][0] - road[i - 1][0]) * shrink, road[i][1] - road[i - 1][1]))
  let heading = 0
  return (progress) => {
    const target = Math.min(1, Math.max(0, progress)) * length[length.length - 1]
    let i = 1
    while (i < road.length - 1 && length[i] < target) i++
    const [a, b] = [road[i - 1], road[i]]
    const part = length[i] > length[i - 1] ? (target - length[i - 1]) / (length[i] - length[i - 1]) : 1
    if (length[i] > length[i - 1]) heading = Math.atan2((b[0] - a[0]) * shrink, b[1] - a[1]) * 180 / Math.PI
    const at: [number, number] = [a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part]
    return { at, done: [...road.slice(0, i), at], heading }
  }
}

/** The short way round from one heading to another, in degrees. */
export const turn = (from: number, to: number) => ((to - from) % 360 + 540) % 360 - 180

const minutesOf = (clock: string) => Number(clock.slice(0, 2)) * 60 + Number(clock.slice(3, 5))
export const clockText = (minutes: number) => [Math.floor(minutes / 60) % 24, Math.floor(minutes) % 60].map((part) => String(part).padStart(2, '0')).join(':')

/** Where the stops of a day stand on a bar from 0 to 1: at their real hours, at least `gap` apart so each can be pressed. */
export function dayMarks(starts: number[], gap = .1): number[] {
  const [first, last] = [starts[0], starts[starts.length - 1]]
  const room = Math.min(gap, 1 / Math.max(1, starts.length - 1))
  const marks = starts.map((start) => last > first ? (start - first) / (last - first) : 0)
  for (let i = 1; i < marks.length; i++) marks[i] = Math.max(marks[i], marks[i - 1] + room)
  for (let i = marks.length - 1, end = 1; i >= 0; i--, end -= room) marks[i] = Math.min(marks[i], end)
  return marks
}

type Timed = Pick<Stop, 'start_time' | 'duration_min'>
/** When a stop starts and ends, in minutes of its day. */
export const stay = (stop: Timed): [number, number] => [minutesOf(stop.start_time), minutesOf(stop.start_time) + stop.duration_min]
/** When one leaves for the next stop and gets there: as late as the road allows, and never before the visit is over. */
export function trip(from: Timed, to: Timed, seconds: number): [number, number] {
  const arrive = stay(to)[0]
  return [Math.min(arrive, Math.max(stay(from)[1], arrive - Math.ceil(seconds / 60))), arrive]
}

const SKY: [number, number, number, number][] = [[0, 26, 40, 72], [300, 44, 62, 98], [390, 255, 179, 107], [480, 255, 244, 214], [720, 255, 255, 255], [930, 255, 226, 168],
  [1035, 255, 138, 76], [1080, 240, 150, 100], [1125, 110, 118, 158], [1200, 44, 64, 102], [1440, 26, 40, 72]]
/** The colour of the light over the city at a minute of the day. */
export function skyAt(minutes: number): string {
  const now = (minutes % 1440 + 1440) % 1440
  const next = SKY.findIndex(([from]) => from > now)
  const [a, b] = [SKY[next - 1], SKY[next]]
  return `rgb(${[1, 2, 3].map((i) => Math.round(a[i] + (b[i] - a[i]) * (now - a[0]) / (b[0] - a[0]))).join(' ')})`
}

export const eased = (t: number) => t < .5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2

/** Slower roads play longer, within what one is willing to watch. */
export const playMs = (seconds: number) => Math.min(12000, Math.max(3500, seconds * 14))

export function roadText(metres: number, seconds: number, locale: 'vi' | 'en'): string {
  const en = locale === 'en'
  const km = (metres / 1000).toLocaleString(en ? 'en-US' : 'vi-VN', { maximumFractionDigits: 1 })
  const minutes = Math.max(1, Math.ceil(seconds / 60)) // rounded up, as in the itinerary
  const hours = Math.floor(minutes / 60), rest = minutes % 60
  const time = hours ? `${hours} ${en ? 'h' : 'giờ'}${rest ? ` ${rest} ${en ? 'min' : 'phút'}` : ''}` : `${minutes} ${en ? 'min' : 'phút'}`
  return `${metres < 1000 ? `${Math.round(metres / 10) * 10} m` : `${km} km`}, ${en ? 'about' : 'khoảng'} ${time}`
}
