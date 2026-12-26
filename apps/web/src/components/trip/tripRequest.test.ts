import test from 'node:test'
import assert from 'node:assert/strict'
import type { TripDraft } from '../../journey'
import { buildTripRequest, emptyTaste, leaveChat, noPlanReasons, placesProblem, readTaste, usesTop5 } from './tripRequest'

const draft: TripDraft = {
  date: '2026-12-26', durationDays: 1, startTime: '17:00', endTime: '22:00', groupSize: 2, budget: 1000000, transport: 'motorcycle',
  intents: ['culture'], originId: '', destinationId: '', lockedPois: ['poi-1'], selected: [{ id: 'exp-1', name: 'Lớp thử', poiId: 'poi-2' }],
  demo: false, modelId: 'x', chatContext: null,
  taste: { companions: 'cap_doi', likes: ['ca_phe', 'handicraft'], identity: 'lan_dau', vibe: ['yen_tinh'], avoid: ['on'], vegetarian: true, pace: 'thong_tha' },
}

test('a saved taste is read back, and anything the API would refuse is dropped', () => {
  assert.deepEqual(readTaste(undefined), emptyTaste) // a draft saved before there was a taste
  assert.deepEqual(readTaste(null), emptyTaste)
  assert.deepEqual(readTaste({ likes: 'x', pace: 'zzz' }), emptyTaste)
  assert.deepEqual(readTaste(JSON.parse(JSON.stringify(draft.taste))), draft.taste)
  assert.deepEqual(
    readTaste({ companions: 'gu:ca_phe', likes: ['ca_phe', 'la', 7, 'ca_phe', 'an_uong'], identity: ['lan_dau'], vibe: ['on'], avoid: ['on', 'xx'], vegetarian: 'yes', pace: 'day' }),
    { ...emptyTaste, likes: ['ca_phe', 'an_uong'], avoid: ['on'], pace: 'day' },
  )
})

test('only a new one-day trip uses the five plans', () => {
  assert.equal(usesTop5({ days: 1, editing: false, fromChat: false }), true)
  assert.equal(usesTop5({ days: 2, editing: false, fromChat: false }), false)
  assert.equal(usesTop5({ days: 1, editing: true, fromChat: false }), false)
  assert.equal(usesTop5({ days: 1, editing: false, fromChat: true }), false)
})

test('the request carries the taste and leaves the rest to the server', () => {
  const body = buildTripRequest(draft, null, null)
  assert.deepEqual(body.origin, { latitude: 10.7769, longitude: 106.7009, label: 'Trung tâm Quận 1' })
  assert.deepEqual(body.destination, body.origin)
  assert.equal(body.buffer_min, 5)
  assert.deepEqual(body.taste, draft.taste)
  assert.ok(!('max_stops' in body) && !('intent_weights' in body))
  assert.deepEqual([body.start_at, body.end_at], ['2026-12-26T17:00:00+07:00', '2026-12-26T22:00:00+07:00'])
  assert.deepEqual([body.group_size, body.budget_vnd, body.travel_mode], [2, 1000000, 'motorcycle'])
  assert.deepEqual([body.must_visit_poi_ids, body.must_visit_experience_ids], [['poi-1'], ['exp-1']])
})

test('a trip ends where it starts unless another end is chosen', () => {
  const hotel = { latitude: 10.78, longitude: 106.69, label: 'Khách sạn thử' }
  const station = { latitude: 10.79, longitude: 106.68, label: 'Ga thử' }
  assert.deepEqual(buildTripRequest(draft, hotel, null).destination, hotel)
  assert.deepEqual(buildTripRequest(draft, hotel, station).destination, station)
})

test('no plan: says why in words, each reason once, never a code', () => {
  for (const locale of ['vi', 'en'] as const) {
    assert.equal(noPlanReasons(['BUFFER_DEADLINE_EXCEEDED', 'DEADLINE_EXCEEDED'], locale).length, 1)
    assert.equal(noPlanReasons(['BUDGET_EXCEEDED', 'OPENING_HOURS_CONFLICT', 'MEAL_TOO_SOON'], locale).length, 2)
    for (const codes of [[], ['SOMETHING_NEW'], ['NO_CANDIDATE_POIS']]) {
      const text = noPlanReasons(codes, locale)
      assert.equal(text.length, 1)
      assert.doesNotMatch(text[0], /[A-Z]_[A-Z]/)
    }
  }
  assert.doesNotMatch(noPlanReasons(['SUGGESTED_HOURS_CONFLICT'], 'vi')[0], /mở cửa/) // our guess, not opening hours
})

test('leaving the chat starts a new one-day trip that keeps the date, the group, the budget and the taste', () => {
  const fresh: TripDraft = { ...draft, date: '2027-01-02', startTime: '09:00', endTime: '16:00', groupSize: 2, budget: 1, transport: 'car', lockedPois: [], selected: [], taste: emptyTaste }
  const fromChat = { ...draft, date: '2027-02-03', durationDays: 3, startTime: '19:00', endTime: '12:00', groupSize: 5, budget: 9, intents: ['food'],
    originId: 'a', destinationId: 'b', chatContext: {} as TripDraft['chatContext'] }
  assert.deepEqual(leaveChat(fromChat, fresh), { ...fresh, date: '2027-02-03', groupSize: 5, budget: 9, transport: 'motorcycle', taste: draft.taste })
  assert.equal(leaveChat({ ...fromChat, date: '' }, fresh).date, '2027-01-02') // the chat may not know the date yet
  assert.equal(usesTop5({ days: leaveChat(fromChat, fresh).durationDays, editing: false, fromChat: false }), true)
})

test('a missing place list stops only what cannot be planned without it, and says whether to wait or to act', () => {
  const picked = { oneDay: false, picks: true, pointMissing: false }
  assert.equal(placesProblem({ ...picked, list: 'loading' }), 'planner.placesLoading')
  assert.equal(placesProblem({ ...picked, list: 'retrying' }), 'planner.placesLoading')
  assert.equal(placesProblem({ ...picked, list: 'failed' }), 'planner.picksNeedList')
  assert.equal(placesProblem({ ...picked, list: 'ready' }), null)
  assert.equal(placesProblem({ ...picked, list: 'failed', picks: false }), null)
  assert.equal(placesProblem({ ...picked, list: 'failed', oneDay: true }), null) // the API knows the places by their ids
})

test('a trip never starts somewhere else because its chosen start point is not known', () => {
  for (const oneDay of [true, false]) {
    const point = { oneDay, picks: false, pointMissing: true }
    assert.equal(placesProblem({ ...point, list: 'loading' }), 'planner.placesLoading')
    assert.equal(placesProblem({ ...point, list: 'failed' }), 'planner.pointNeedsList')
    assert.equal(placesProblem({ ...point, list: 'ready' }), 'planner.pointGone')
  }
})
