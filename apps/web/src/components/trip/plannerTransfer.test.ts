import assert from 'node:assert/strict'
import test from 'node:test'
import { conciergeDraft, hasUnusableLock, inclusiveDays, matchChatStops, resolveClassSlot } from './plannerTransfer'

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
