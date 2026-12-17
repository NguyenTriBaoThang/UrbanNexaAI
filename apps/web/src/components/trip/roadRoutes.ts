import type { Itinerary, Place } from '../../api/trips'

type RoadMode = 'motorcycle' | 'car'

// Chat uses Vietnamese mode names. Only the server translates these API modes to Goong vehicles.
function roadMode(mode?: string): RoadMode | null {
  switch (mode) {
    case 'xe-may':
    case 'xe-may-rieng':
    case 'motorcycle':
      return 'motorcycle'
    case 'grab':
    case 'o-to':
    case 'o-to-rieng':
    case 'car':
    case 'driving':
      return 'car'
    default:
      return null
  }
}

export function roadSegments(itinerary: Itinerary | null, places: Record<string, Place>, travelMode?: string) {
  const segments: { day: number; origin: Place; destination: Place; mode: RoadMode }[] = []

  function add(day: number, from: number | null, to: number | null, mode: RoadMode | null) {
    if (!mode || from == null || to == null) return
    const origin = places[from], destination = places[to]
    if (origin && destination && (origin.lat !== destination.lat || origin.lon !== destination.lon)) {
      segments.push({ day, origin, destination, mode })
    }
  }

  itinerary?.days.forEach((day, index) => {
    // A motorized trip can contain walking legs. Never replace them or missing hub endpoints.
    if (day.legs?.length) {
      for (const leg of day.legs) add(index, leg.from_place_id, leg.to_place_id, roadMode(leg.mode))
      return
    }
    // Older saved itineraries have only ordered stops and the trip-level mode.
    const stops = day.stops.map(stop => stop.place_id)
    const stay = itinerary.stay_place_id
    const points = stay == null ? stops : [stay, ...stops, stay]
    const mode = roadMode(travelMode)
    for (let i = 1; i < points.length; i++) add(index, points[i - 1], points[i], mode)
  })
  return segments
}
