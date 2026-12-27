import assert from 'node:assert/strict'
import test from 'node:test'
import { buildTripRequest } from './tripRequest'
import { chatWeights, chosenWeights, conciergeDraft, hasUnusableLock, inclusiveDays, matchChatStops, plannerInterests, resolveClassSlot, sentWeights, savedTripIntro } from './plannerTransfer'

test('selected Chat stops map to distinct catalog IDs and deselection clears them', () => {
  const stop = { name: 'Bưu điện', placeId: 7, latitude: 10.78, longitude: 106.70 }
  const poi = { ...stop, name: ' BƯU ĐIỆN ', id: 'post-office' }
  assert.deepEqual(matchChatStops([stop, stop], [7], [poi]), { ids: ['post-office'], missing: [] })
  assert.deepEqual(matchChatStops([stop], [], [poi]), { ids: [], missing: [] })
  assert.deepEqual(matchChatStops([stop], [7], [poi, { ...poi, id: 'other' }]).missing, [stop.name])
  assert.deepEqual(matchChatStops([stop], [7], [{ ...poi, latitude: 12 }]).ids, [])
})

test('editing preserves inclusive trip dates across a month boundary', () => {
  assert.equal(inclusiveDays('2027-01-31', '2027-02-02'), 3)
  assert.equal(inclusiveDays('2027-01-31', '2027-01-31'), 1)
})

test('names a linked place the planner cannot lock', () => {
  const offered = [{ id: 'a' }, { id: 'b' }]
  assert.equal(hasUnusableLock(['a'], offered), false)
  assert.equal(hasUnusableLock(['a', 'community'], offered), true)
  assert.equal(hasUnusableLock(['a'], []), true)
  assert.equal(hasUnusableLock([], []), false)
})

test('a saved taste trip gives the old planner only interests it knows', () => {
  assert.deepEqual(plannerInterests(['an_uong', 'lich_su', 'nghe_thuat', 'bar_nhac']), ['food', 'culture', 'entertainment'])
  assert.deepEqual(plannerInterests(['handicraft', 'nature', 'ẩm_thực']), ['handicraft', 'nature', 'food'])
  assert.deepEqual(plannerInterests(['general', 'toString']), [])
})

test('a saved taste trip gives the older chat its four interests, adding up to 1', () => {
  assert.deepEqual(chatWeights(['an_uong', 'lich_su', 'nghe_thuat']), { 'thủ_công': 0, 'ẩm_thực': 0.5, 'văn_hóa': 0.5, 'thư_giãn': 0 })
  assert.deepEqual(chatWeights(['thien_nhien']), { 'thủ_công': 0, 'ẩm_thực': 0, 'văn_hóa': 0, 'thư_giãn': 1 })
  assert.deepEqual(chatWeights(['ca_phe']), { 'thủ_công': 0, 'ẩm_thực': 1, 'văn_hóa': 0, 'thư_giãn': 0 })
  assert.equal(chatWeights(['mua_sam', 'general']), null)
})

test('even weights are sent to the older chat but never kept as the traveler\'s choices', () => {
  const even = { 'thủ_công': 0.25, 'ẩm_thực': 0.25, 'văn_hóa': 0.25, 'thư_giãn': 0.25 }
  const food = { 'thủ_công': 0, 'ẩm_thực': 1, 'văn_hóa': 0, 'thư_giãn': 0 }
  assert.deepEqual(sentWeights({}), even)
  assert.deepEqual(sentWeights(food), food)
  assert.deepEqual(chosenWeights(even), {})
  assert.deepEqual(chosenWeights(food), food)
})

test('the chat says the interests of a saved trip are ready only when it has some', () => {
  const trip = { origin_label: 'Ga thử', destination_label: null }
  assert.match(savedTripIntro(trip, true, 'vi'), /ngân sách và sở thích đã sẵn sàng/)
  assert.match(savedTripIntro(trip, true, 'en'), /budget, and interests are ready/)
  assert.doesNotMatch(savedTripIntro(trip, false, 'vi'), /sở thích/)
  assert.doesNotMatch(savedTripIntro(trip, false, 'en'), /interests/)
  assert.match(savedTripIntro(trip, false, 'vi'), /số người và ngân sách đã sẵn sàng/)
})

test('concierge transfers the confirmed request, including the exact slot and local deadline', () => {
  const point = { latitude: 10.78, longitude: 106.7 }
  const lock = { slot_id: 'ten', experience_id: 'pottery', poi_id: 'studio' }
  const draft = conciergeDraft({
    origin: point, destination: point, group_size: 3, budget_vnd: 3_000_000, travel_mode: 'motorcycle',
    start_at: '2030-12-21T02:00:00Z', end_at: '2030-12-21T09:00:00Z',
    locked_slots: [lock], intent_weights: { culture: 1 },
  }, { name: 'lớp gốm', start_time: '10:00' })
  assert.deepEqual([draft.date, draft.startTime, draft.endTime, draft.groupSize, draft.budget],
    ['2030-12-21', '09:00', '16:00', 3, 3_000_000])
  assert.equal(draft.fixedVisit?.start_time, '10:00')
  assert.deepEqual(draft.concierge.locked_slots, [lock])
})

test('a chat trip opened in the planner asks for the same taste, places and kept class', () => {
  const point = { latitude: 10.78, longitude: 106.7 }
  const taste = { companions: 'cap_doi', likes: ['lich_su'], identity: null, vibe: [], avoid: ['xep_hang'], vegetarian: true, pace: 'thong_tha' as const }
  const lock = { slot_id: 'ten', experience_id: 'pottery', poi_id: 'studio' }
  const draft = conciergeDraft({
    origin: point, destination: point, group_size: 4, budget_vnd: 3_000_000, travel_mode: 'motorcycle',
    start_at: '2030-12-21T02:00:00Z', end_at: '2030-12-21T08:00:00Z', buffer_min: 10, taste,
    must_visit_poi_ids: ['museum'], prefer_poi_ids: ['cafe'], excluded_poi_ids: ['market'], locked_slots: [lock],
  })
  const request = buildTripRequest(draft, null, null, [lock])
  assert.deepEqual(request.taste, taste)
  assert.deepEqual(request.must_visit_poi_ids, ['museum'])
  assert.deepEqual(request.prefer_poi_ids, ['cafe'])
  assert.deepEqual(request.excluded_poi_ids, ['market'])
  assert.deepEqual(request.locked_slots, [lock])
  assert.deepEqual([request.group_size, request.buffer_min, request.start_at, request.end_at],
    [4, 10, '2030-12-21T09:00:00+07:00', '2030-12-21T15:00:00+07:00'])
  // Picking a place left out in the chat wins over leaving it out.
  assert.deepEqual(buildTripRequest({ ...draft, lockedPois: ['market'] }, null, null).excluded_poi_ids, [])
})

test('workspace requires a unique catalog slot at the right venue, day, hour and capacity', async () => {
  const stop = { placeId: 18, name: 'Xưởng Gốm', latitude: 10.77, longitude: 106.71 }
  const query = {
    visit: { name: 'pottery class', start_time: '10:00', day: 2, place_id: stop.placeId },
    start: '2030-12-20T02:00:00Z', end: '2030-12-21T09:00:00Z', group: 3, budget: 3_000_000,
    stops: [stop], pois: [{ ...stop, id: 'studio' }], locale: 'vi',
  }
  const slot = { id: 'ten', start_at: '2030-12-21T03:00:00Z', end_at: '2030-12-21T04:00:00Z',
    available_reported: 5, available_remaining: 3, status: 'open' }
  const catalog = (...slots: typeof slot[]) => async () => [
    { name: 'Lớp làm gốm', id: 'class', poi_id: 'studio', slots },
  ] as unknown as import('../../types').Experience[]
  assert.deepEqual(await resolveClassSlot(query, catalog(slot)), { slot_id: 'ten', experience_id: 'class', poi_id: 'studio' })
  await assert.rejects(resolveClassSlot({ ...query, slotIds: ['ten'] }, catalog({ ...slot, id: 'replacement' })), /10:00/)
  const pinned = await resolveClassSlot({ ...query, slotIds: ['ten'] }, catalog(slot, { ...slot, id: 'other' }))
  assert.equal(pinned?.slot_id, 'ten')
  for (const load of [
    catalog({ ...slot, available_remaining: 2 }), catalog({ ...slot, status: 'cancelled' }),
    catalog({ ...slot, start_at: '2030-12-20T03:00:00Z' }), catalog({ ...slot, start_at: '2030-12-21T03:30:00Z' }),
    catalog(slot, { ...slot, id: 'other' }),
  ]) await assert.rejects(resolveClassSlot(query, load), /10:00/)
  await assert.rejects(resolveClassSlot({ ...query, pois: [] }, catalog(slot)), /10:00/)
  await assert.rejects(resolveClassSlot({ ...query, end: '2030-12-21T03:30:00Z' }, catalog(slot)), /10:00/)
})
