import assert from 'node:assert/strict'
import test from 'node:test'
import { chatWeights, chosenWeights, hasUnusableLock, inclusiveDays, matchChatStops, plannerInterests, sentWeights, savedTripIntro } from './plannerTransfer'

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
