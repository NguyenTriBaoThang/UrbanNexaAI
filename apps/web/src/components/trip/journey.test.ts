import { test } from 'node:test'
import assert from 'node:assert/strict'
import { clockText, dayMarks, journeyLegs, journeyTotal, pathOf, plannedMode, playMs, roadText, skyAt, trip as travel, turn, type Road } from './journey.ts'
import { nextStop, stayOf, tourStops } from './place.ts'
import type { Itinerary, Place } from '../../api/trips'

const places = Object.fromEntries([1, 2, 3].map(id => [id, { id, lat: 10 + id, lon: 106 + id } as Place]))
const trip = (legs: [number | null, number | null, string][], stay: number | null = null) => ({
  stay_place_id: stay, days: [{ stops: [{ place_id: 1 }, { place_id: 2 }, { place_id: 3 }], legs: legs.map(([from_place_id, to_place_id, mode]) => ({ from_place_id, to_place_id, mode })) }],
}) as Itinerary

test('a chosen vehicle keeps the walks that were planned as walks', () => {
  const plan = trip([[1, 2, 'walk'], [2, 3, 'xe-may']])
  assert.equal(plannedMode(plan), 'motorcycle')
  assert.deepEqual(journeyLegs(plan, places, 'car').map(leg => leg.key), ['walking:1:2', 'car:2:3'])
  assert.deepEqual(journeyLegs(plan, places, 'walking').map(leg => leg.key), ['walking:1:2', 'walking:2:3'])
})

test('the planned vehicle is the one of most legs', () => {
  assert.equal(plannedMode(trip([[1, 2, 'grab'], [2, 3, 'o-to']])), 'car')
  assert.equal(plannedMode(trip([[1, 2, 'walk'], [2, 3, 'walk']])), 'walking')
  assert.equal(plannedMode(null), 'motorcycle')
})

test('older trips without legs go from the hotel through the stops and back; unknown places never bridge others', () => {
  assert.deepEqual(journeyLegs(trip([], 3), places, 'car').map(leg => [leg.from.id, leg.to.id]), [[3, 1], [1, 2], [2, 3], [3, 3]])
  assert.deepEqual(journeyLegs(trip([[null, 1, 'car'], [1, 999, 'car'], [999, 3, 'car']]), places, 'car'), [])
})

test('a total with a missing road is no total', () => {
  const legs = journeyLegs(trip([[1, 2, 'grab'], [2, 3, 'grab']]), places, 'car')
  const road = { distance_m: 1200, duration_sec: 300 } as Road
  assert.equal(journeyTotal(legs, new Map([[legs[0].key, road], [legs[1].key, null]])), null)
  assert.deepEqual(journeyTotal(legs, new Map(legs.map(leg => [leg.key, road]))), { metres: 2400, seconds: 600 })
  assert.equal(journeyTotal([], new Map()), null)
})

test('the vehicle moves by road length, faces along the road and ends on its last point', () => {
  const path = pathOf([[106, 0], [106.03, 0], [106.03, 0], [106.02, 0]])
  assert.deepEqual(path(0), { at: [106, 0], done: [[106, 0], [106, 0]], heading: 90 })
  assert.ok(Math.abs(path(.5).at[0] - 106.02) < 1e-9)
  assert.equal(path(.9).heading, -90)
  assert.equal(path(.9).done.length, 4)
  assert.ok(Math.abs(path(1).at[0] - 106.02) < 1e-9)
  assert.deepEqual(pathOf([[106, 10], [106, 10]])(.5).at, [106, 10])
  assert.deepEqual([turn(350, 10), turn(10, 350), turn(-90, 90)], [20, -20, -180])
})

test('the clock leaves after the visit and arrives when the itinerary says', () => {
  const from = { start_time: '09:00', duration_min: 60 }
  assert.deepEqual(travel(from, { start_time: '10:30', duration_min: 30 }, 460), [622, 630]) // free time first, then the road
  assert.deepEqual(travel(from, { start_time: '10:05', duration_min: 30 }, 900), [600, 605]) // a slower vehicle than planned
  assert.deepEqual(travel(from, { start_time: '09:50', duration_min: 30 }, 60), [590, 590]) // an itinerary with a conflict
  assert.deepEqual([clockText(605.9), clockText(1450)], ['10:05', '00:10'])
  assert.deepEqual([skyAt(0), skyAt(720), skyAt(1440)], ['rgb(26 40 72)', 'rgb(255 255 255)', 'rgb(26 40 72)'])
})

test('playing time and road text', () => {
  assert.deepEqual([playMs(10), playMs(400), playMs(9000)], [3500, 5600, 12000])
  assert.equal(roadText(2345, 480, 'vi'), '2,3 km, khoảng 8 phút')
  assert.equal(roadText(640, 20, 'en'), '640 m, about 1 min')
  assert.equal(roadText(12000, 4200, 'vi'), '12 km, khoảng 1 giờ 10 phút')
})

test('the marks of a day stand at their real hours and never on top of each other', () => {
  assert.deepEqual(dayMarks([540, 720, 1140]), [0, .3, 1])
  assert.deepEqual(dayMarks([600]), [0])
  assert.deepEqual(dayMarks([]), [])
  const close = dayMarks([540, 545, 1130, 1135, 1140])
  close.slice(1).forEach((at, i) => assert.ok(at - close[i] >= .1 - 1e-9, `${close}`))
  assert.ok(close[0] >= 0 && close[4] <= 1)
  // More stops than the bar has room for, and stops at the same minute, are spread evenly.
  assert.deepEqual(dayMarks([600, 600, 600], .9), [0, .5, 1])
})

test('legs from and to the hotel do not shift the stops', () => {
  const known = { ...places, 9: { id: 9, lat: 10, lon: 106 } as Place }
  const legs = [[9, 1, 'xe-may'], [1, 2, 'xe-may'], [2, 3, 'walk'], [3, 9, 'xe-may']] as [number, number, string][]
  const plan = trip(legs, 9)
  plan.days.push(plan.days[0])
  const between = journeyLegs(plan, known, 'motorcycle').filter(leg => leg.from.id !== 9 && leg.to.id !== 9)
  assert.deepEqual(between.map(leg => [leg.day, leg.from.id, leg.to.id]), [[0, 1, 2], [0, 2, 3], [1, 1, 2], [1, 2, 3]])
  assert.deepEqual(tourStops(plan).length, 6)
  assert.deepEqual(nextStop(tourStops(plan), 'stay', 1, 1), { day: 1, stop: 0 })
  // A hotel nobody sent the facts of is no hotel: its legs go, the others stay.
  assert.equal(stayOf(plan, places), undefined)
  assert.equal(journeyLegs(plan, places, 'motorcycle').length, 4)
})
