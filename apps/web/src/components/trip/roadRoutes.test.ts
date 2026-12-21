import { test } from 'node:test'
import assert from 'node:assert/strict'
import { roadCoordinates, roadSegments, routeRequest } from './roadRoutes.ts'
import type { Itinerary, Place } from '../../api/trips'

const places = Object.fromEntries([1, 2, 3].map(id => [id, { id, lat: 10 + id, lon: 106 + id } as Place]))
test('road segments preserve day order and hotel return', () => {
  const trip = { stay_place_id: 3, days: [{ stops: [{ place_id: 1 }, { place_id: 2 }] }] } as Itinerary
  assert.deepEqual(roadSegments(trip, places, 'xe-may').map(s => [s.day, s.origin.id, s.destination.id]), [[0, 3, 1], [0, 1, 2], [0, 2, 3]])
})
test('missing stop coordinates never bridge unrelated stops', () => {
  const trip = { stay_place_id: null, days: [{ stops: [{ place_id: 1 }, { place_id: 999 }, { place_id: 2 }] }] } as Itinerary
  assert.equal(roadSegments(trip, places, 'xe-may').length, 0)
  assert.equal(roadSegments(null, places).length, 0)
})


test('trip modes use the road API vocabulary for legacy itineraries', () => {
  const trip = { stay_place_id: null, days: [{ stops: [{ place_id: 1 }, { place_id: 2 }] }] } as Itinerary
  for (const mode of ['xe-may', 'xe-may-rieng', 'motorcycle']) {
    assert.equal(roadSegments(trip, places, mode)[0].mode, 'motorcycle')
  }
  for (const mode of ['grab', 'o-to-rieng', 'car', 'driving']) {
    assert.equal(roadSegments(trip, places, mode)[0].mode, 'car')
  }
  for (const mode of ['walk', 'walking', 'bike', 'transit', undefined]) {
    assert.deepEqual(roadSegments(trip, places, mode), [])
  }
})

test('use each directed leg without substituting vehicle routes for walks or hubs', () => {
  const trip = { stay_place_id: 3, days: [{ stops: [], legs: [
    { from_place_id: null, to_place_id: 1, mode: 'o-to' },
    { from_place_id: 1, to_place_id: 2, mode: 'walk' },
    { from_place_id: 2, to_place_id: 3, mode: 'xe-may' },
    { from_place_id: 3, to_place_id: 2, mode: 'o-to' },
  ] }] } as Itinerary
  assert.deepEqual(roadSegments(trip, places, 'grab').map(s => [s.origin.id, s.destination.id, s.mode]),
    [[2, 3, 'motorcycle'], [3, 2, 'car']])
})

test('M2 route requests use the departure after the visit in Vietnam time', () => {
  const trip = { stay_place_id: null, days: [{ date: '2030-10-01', stops: [
    { place_id: 1, start_time: '06:10', duration_min: 20 }, { place_id: 2 },
  ] }] } as Itinerary
  const [leg] = roadSegments(trip, places, 'car')
  const preview = '2030-11-05T00:00:00Z'
  assert.deepEqual(routeRequest(leg, preview), {
    origin: { id: '1', latitude: 11, longitude: 107 },
    destination: { id: '2', latitude: 12, longitude: 108 },
    mode: 'car', departure_at: '2030-09-30T23:30:00.000Z',
  })
  assert.equal(routeRequest({ ...leg, departureAt: undefined }, preview).departure_at, preview)
})

test('M2 map accepts only routed GeoJSON and preserves longitude first', () => {
  const request = {
    origin: { latitude: 11, longitude: 107 }, destination: { latitude: 12, longitude: 108 },
    mode: 'car' as const, departure_at: '2030-11-05T00:00:00Z', source: 'test',
    network_version: null, is_realtime: false, departure_applied: false,
  }
  const coordinates: [number, number][] = [[107, 11], [108, 12]]
  assert.deepEqual(roadCoordinates({ ...request, status: 'ok', distance_m: 100, duration_sec: 61,
    duration_precision: 'second', geometry: { type: 'LineString', coordinates } }), coordinates)
  assert.throws(() => roadCoordinates({ ...request, status: 'fallback_haversine', distance_m: 100,
    duration_sec: 60, duration_precision: 'minute', geometry: null }))
  assert.throws(() => roadCoordinates({ ...request, status: 'unreachable', distance_m: null,
    duration_sec: null, duration_precision: null, geometry: null }))
})

test('a second visit uses its own departure after a hub and a walk', () => {
  const stops = [
    { place_id: 1, start_time: '08:00', duration_min: 10 },
    { place_id: 2, start_time: '09:00', duration_min: 20 },
    { place_id: 1, start_time: '11:00', duration_min: 30 },
    { place_id: 3, start_time: '13:00', duration_min: 30 },
  ]
  const legs = [
    { from_place_id: null, to_place_id: 1, mode: 'car' },
    { from_place_id: 1, to_place_id: 2, mode: 'car' },
    { from_place_id: 2, to_place_id: 1, mode: 'walk' },
    { from_place_id: 1, to_place_id: 3, mode: 'car' },
  ]
  const trip = { stay_place_id: null, days: [{ date: '2030-10-01', stops, legs }] } as Itinerary
  assert.deepEqual(roadSegments(trip, places).map(s => s.departureAt), [
    '2030-10-01T01:10:00.000Z', '2030-10-01T04:30:00.000Z',
  ])
  trip.days[0].legs = []
  assert.equal(roadSegments(trip, places, 'car')[2].departureAt, '2030-10-01T04:30:00.000Z')
})

test('walking uses a ready graph revision and never sends it with a vehicle request', () => {
  const trip = { stay_place_id: null, days: [{ stops: [], legs: [
    { from_place_id: 1, to_place_id: 2, mode: 'walk' },
    { from_place_id: 2, to_place_id: 3, mode: 'xe-may' },
  ] }] } as Itinerary
  assert.deepEqual(roadSegments(trip, places, 'car', null).map(leg => leg.mode), ['motorcycle'])
  const [walk, moto] = roadSegments(trip, places, 'car', 'hcmc-test')
  assert.equal(walk.mode, 'walking')
  assert.equal(routeRequest(walk, '2030-01-01T01:00:00Z').network_version, 'hcmc-test')
  assert.equal(routeRequest(moto, '2030-01-01T01:00:00Z').network_version, undefined)
})
