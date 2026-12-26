import assert from 'node:assert/strict'
import test from 'node:test'
import { hasUnusableLock, inclusiveDays, matchChatStops, plannerInterests } from './plannerTransfer'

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
