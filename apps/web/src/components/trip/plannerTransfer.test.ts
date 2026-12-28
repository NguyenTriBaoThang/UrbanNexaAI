import assert from 'node:assert/strict'
import test from 'node:test'
import { buildTripRequest } from './tripRequest'
import { chatWeights, chosenWeights, conciergeDraft, dropClass, hasUnusableLock, keptSessions, slotLocks, unusedInDays, inclusiveDays, matchChatStops, plannerInterests, resolveClassSlot, sentWeights, savedTripIntro } from './plannerTransfer'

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

test('a round trip uses the market entrance and only the original day receives the rain preference', () => {
  const point = { latitude: 10.78, longitude: 106.7 }
  const market = { ...point, poi_id: 'market', entrance_id: 'east' }
  const draft = conciergeDraft({
    origin: market, destination: market, group_size: 2, budget_vnd: 500_000, travel_mode: 'walking',
    start_at: '2030-12-21T02:00:00Z', end_at: '2030-12-21T05:00:00Z', prefer_indoor: true,
    activity_roles: ['an_trua', 'trien_lam'], taste: { ...kept().taste, likes: ['an_uong', 'nghe_thuat'] },
  })
  const original = buildTripRequest(draft, point, point)
  assert.deepEqual([original.origin, original.destination, original.prefer_indoor], [market, market, true])
  assert.deepEqual(original.activity_roles, ['an_trua', 'trien_lam'])
  assert.deepEqual(buildTripRequest({ ...draft, taste: { ...draft.taste, likes: ['an_uong'] } }, point, point).activity_roles, ['an_trua'])
  const other = buildTripRequest({ ...draft, date: '2030-12-22' }, { ...point, latitude: 10.77 }, point)
  assert.equal(other.origin.poi_id, undefined)
  assert.equal(other.prefer_indoor, false)
})

const kept = () => {
  const point = { latitude: 10.78, longitude: 106.7 }
  return conciergeDraft({
    origin: point, destination: point, group_size: 2, budget_vnd: 3_000_000, travel_mode: 'motorcycle',
    start_at: '2030-12-21T02:00:00Z', end_at: '2030-12-21T08:00:00Z', prefer_poi_ids: ['cafe', 'museum'], excluded_poi_ids: ['market'],
    must_visit_poi_ids: ['museum'], taste: { companions: null, likes: ['lich_su'], identity: null, vibe: [], avoid: ['on'], vegetarian: true, pace: 'vua' },
    locked_slots: [{ slot_id: 'gom-21', experience_id: 'gom', poi_id: 'studio' }, { slot_id: 've-21', experience_id: 've', poi_id: 'studio' }],
  }, { name: 'lớp gốm', start_time: '10:00' }, {
    places: { cafe: 'Quán A', market: 'Chợ B' },
    sessions: { 'gom-21': { name: 'Lớp làm gốm', start_at: '2030-12-21T03:00:00Z' }, 've-21': { name: 'Lớp vẽ', start_at: '2030-12-21T06:00:00Z' } },
  })
}

test('another day drops the sessions nobody asked for and looks the class up again', async () => {
  const draft = kept()
  const slot = (id: string, start: string) => ({ id, start_at: start, end_at: start.replace('T03', 'T04'), available_reported: 5, available_remaining: 5, status: 'open' })
  const load = async () => [
    { name: 'Lớp làm gốm', id: 'gom', poi_id: 'studio', slots: [slot('gom-21', '2030-12-21T03:00:00Z'), slot('gom-22', '2030-12-22T03:00:00Z')] },
    { name: 'Lớp gốm khác', id: 'gom-2', poi_id: 'other', slots: [slot('khac-22', '2030-12-22T03:00:00Z')] },
  ] as unknown as import('../../types').Experience[]
  const ask = (date: string, booked: string[] = [], trip = draft) => slotLocks({ ...trip, date }, {
    start: `${date}T02:00:00Z`, end: `${date}T08:00:00Z`, group: 2, budget: 3_000_000, locale: 'vi', booked,
  }, load).then((locks) => locks.map((lock) => lock.slot_id))
  assert.deepEqual(await ask('2030-12-21'), ['gom-21', 've-21'])
  assert.deepEqual(await ask('2030-12-21', [], {
    ...draft, fixedVisit: { name: 'học làm gốm', start_time: '10:00' },
  }), ['gom-21', 've-21'])
  assert.deepEqual(await ask('2030-12-22'), ['gom-22'])
  assert.deepEqual(await ask('2030-12-22', ['ve-21']), ['ve-21', 'gom-22'])  // booked, so it stays
  assert.deepEqual(await ask('2030-12-22', [], { ...draft, fixedVisit: null }), [])
  await assert.rejects(ask('2030-12-23'), /10:00/)
})

test('the sessions in force are named, the class to keep on its own', () => {
  const draft = kept()
  assert.deepEqual(keptSessions(draft, []).map(({ slot_id, name }) => [slot_id, name]), [['ve-21', 'Lớp vẽ']])
  assert.deepEqual(keptSessions({ ...draft, date: '2030-12-22' }, []), [])
  assert.deepEqual(keptSessions({ ...draft, date: '2030-12-22' }, ['ve-21']).map(({ slot_id }) => slot_id), ['ve-21'])
  const dropped = dropClass({ ...draft, date: '2030-12-22' })
  assert.deepEqual([dropped.fixedVisit, dropped.concierge?.locked_slots?.map(({ slot_id }) => slot_id)], [null, ['ve-21']])
})

test('a trip of several days names what it does not use', () => {
  const words = { t: (key: string) => key, taste: (group: string, code: string) => `${group}:${code}` }
  assert.deepEqual(unusedInDays(kept(), words), ['ask.wanted', 'ask.leftOut', 'planner.avoid: ngai:on', 'planner.vegetarian'])
  assert.deepEqual(unusedInDays({ ...kept(), concierge: null }, words), [])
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
