import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mealOf } from './tripState.ts'
import { buildTripPrintModel } from './tripPrint.ts'
import type { Itinerary } from '../../api/trips'

test('meal boundaries', () => {
  assert.equal(mealOf('an-uong', '10:00'), null)
  assert.equal(mealOf('an-uong', '11:00'), 'Bữa trưa')
  assert.equal(mealOf('an-uong', '11:00', 'en'), 'Lunch')
  assert.equal(mealOf('an-uong', '21:00', 'en'), null)
  assert.equal(mealOf('cafe', '11:00'), null)
})
test('print uses the selected snapshot and does not invent missing places', () => {
  const itinerary: Itinerary = { stay_place_id: 9, total_cost: 45000, summary: '', conflicts: [], days: [{ date: null, rain_chance: null, legs: [], stops: [{ place_id: 1, start_time: '09:00', duration_min: 60, reason: 'Cafe', pinned: false, est_cost: 45000 }] }] }
  const model = buildTripPrintModel('TP.HCM', 2, itinerary, {}, '2026-10-17T00:00:00Z')
  assert.equal(model.version, 2)
  assert.equal(model.stayName, null)
  assert.equal(model.days[0].stops[0].placeName, 'Địa điểm không xác định')
  assert.deepEqual(model.total, { vnd: 45000, estimated: true, unknown: 0 })
})
