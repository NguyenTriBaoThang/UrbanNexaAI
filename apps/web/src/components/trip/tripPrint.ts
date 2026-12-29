import type { Itinerary, Leg, Place } from '../../api/trips'
import { stayOf } from './place'
import { multiDayTotal, unchecked } from './stopFacts'

export type TripPrintModel = {
  destination: string; version: number | null; exportedAt: string; stay: Place | null; travelers: number | null
  total: ReturnType<typeof multiDayTotal>; unchecked: boolean; conflicts: string[]
  days: Array<{
    date: string | null
    stops: Array<{ startTime: string; placeName: string; reason: string; cost: number; basis?: string | null; kind: string; minutes: number; place?: Place }>
    legs: Array<{ fromLabel: string; toLabel: string; leg: Leg }>
  }>
}

const UNKNOWN_PLACE = 'Địa điểm không xác định'
const HUB_LABEL = 'Bến/sân bay'

function placeLabel(placeId: number | null, places: Record<string, Place>): string {
  if (placeId == null) return HUB_LABEL
  return places[placeId]?.name ?? UNKNOWN_PLACE
}

export function buildTripPrintModel(
  destination: string, version: number | null, itinerary: Itinerary, places: Record<string, Place>,
  exportedAt: string, travelers: number | null = null,
): TripPrintModel {
  return {
    destination,
    version,
    exportedAt,
    stay: stayOf(itinerary, places) ?? null,
    travelers,
    total: multiDayTotal(itinerary, places),
    unchecked: unchecked(itinerary, places),
    conflicts: itinerary.conflicts.map((conflict) => conflict.message),
    days: itinerary.days.map((day) => ({
      date: day.date,
      stops: day.stops.map((stop) => ({
        startTime: stop.start_time,
        placeName: placeLabel(stop.place_id, places),
        reason: stop.reason,
        cost: stop.est_cost,
        basis: stop.cost_basis,
        kind: places[stop.place_id]?.kind ?? '',
        minutes: stop.duration_min,
        place: places[stop.place_id],
      })),
      legs: day.legs.map((leg) => ({
        fromLabel: placeLabel(leg.from_place_id, places),
        toLabel: placeLabel(leg.to_place_id, places),
        leg,
      })),
    })),
  }
}
