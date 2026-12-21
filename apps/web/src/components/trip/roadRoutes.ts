import type { Itinerary, Place } from '../../api/trips'
import type { RouteRequest, RouteResult } from '../../types/routing'

type RoadMode = Extract<RouteRequest['mode'], 'motorcycle' | 'car' | 'walking'>
type RoadSegment = { day: number; origin: Place; destination: Place; mode: RoadMode; departureAt?: string; networkVersion?: string }

export function routeRequest(segment: RoadSegment, previewTime: string): RouteRequest {
  const endpoint = (place: Place) => ({ id: String(place.id), latitude: place.lat, longitude: place.lon })
  return {
    origin: endpoint(segment.origin),
    destination: endpoint(segment.destination),
    mode: segment.mode,
    ...(segment.networkVersion ? { network_version: segment.networkVersion } : {}),
    departure_at: segment.departureAt ?? previewTime,
  }
}

export function roadCoordinates(result: RouteResult) {
  if (result.status !== 'ok' || result.geometry?.type !== 'LineString' || result.geometry.coordinates.length < 2) {
    throw new Error('No road geometry for this leg')
  }
  return result.geometry.coordinates
}

// Chat uses Vietnamese mode names. Only the server translates these API modes to Goong vehicles.
function roadMode(mode?: string, walkingVersion?: string | null): RoadMode | null {
  switch (mode) {
    case 'walk':
    case 'walking':
      return walkingVersion ? 'walking' : null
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

export function roadSegments(itinerary: Itinerary | null, places: Record<string, Place>, travelMode?: string, walkingVersion?: string | null) {
  const segments: RoadSegment[] = []

  function add(day: number, from: number | null, to: number | null, mode: RoadMode | null, stopIndex: number) {
    if (!mode || from == null || to == null) return
    const origin = places[from], destination = places[to]
    if (origin && destination && (origin.lat !== destination.lat || origin.lon !== destination.lon)) {
      const plan = itinerary?.days[day]
      const stop = plan?.stops[stopIndex]
      const start = plan?.date && stop?.place_id === from ? Date.parse(`${plan.date}T${stop.start_time}+07:00`) : NaN
      const departureAt = stop && Number.isFinite(start) && Number.isFinite(stop.duration_min)
        ? new Date(start + stop.duration_min * 60000).toISOString() : undefined
      const networkVersion = mode === 'walking' ? walkingVersion ?? undefined : undefined
      segments.push({ day, origin, destination, mode, departureAt, networkVersion })
    }
  }

  itinerary?.days.forEach((day, index) => {
    // A motorized trip can contain walking legs. Never replace them or missing hub endpoints.
    if (day.legs?.length) {
      // A hotel or a hub can precede the first visit. Use the visit index for repeated places.
      const offset = day.legs[0].from_place_id === day.stops[0]?.place_id ? 0 : 1
      day.legs.forEach((leg, i) => add(index, leg.from_place_id, leg.to_place_id, roadMode(leg.mode, walkingVersion), i - offset))
      return
    }
    // Older saved itineraries have only ordered stops and the trip-level mode.
    const stops = day.stops.map(stop => stop.place_id)
    const stay = itinerary.stay_place_id
    const points = stay == null ? stops : [stay, ...stops, stay]
    const mode = roadMode(travelMode, walkingVersion)
    const offset = stay == null ? 0 : 1
    for (let i = 1; i < points.length; i++) add(index, points[i - 1], points[i], mode, i - 1 - offset)
  })
  return segments
}
