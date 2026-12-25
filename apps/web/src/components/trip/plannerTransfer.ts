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
