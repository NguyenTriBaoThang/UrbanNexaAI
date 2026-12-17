import { test } from 'node:test'
import assert from 'node:assert/strict'
import { roadSegments } from './roadRoutes.ts'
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
