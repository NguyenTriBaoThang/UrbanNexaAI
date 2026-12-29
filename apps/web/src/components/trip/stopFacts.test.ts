import test from 'node:test'
import assert from 'node:assert/strict'
import { legText, cautionText, deltaKnown, freeText, keepOwnerNotes, multiDayTotal, onlyFreeVisits, priceText, proposalKey, proposalStop, reasonsText, referencePrice, roomPrice, stayText, stopPrice, ticketText, totalText, tripTotal, trustCounts, trustText, unchecked, type StopFacts } from './stopFacts'

const s: StopFacts = { cost_basis: 'free', cost_vnd: 0, trust: 'verified' }

test('a stop price says where it comes from', () => {
  assert.equal(priceText({ ...s, cost_basis: 'level', price_level: 'vua', cost_vnd: 300000 }, 2, 'vi'), 'Vừa phải, khoảng 60 đến 300 nghìn/người')
  assert.equal(priceText({ ...s, cost_basis: 'listed', cost_vnd: 160000 }, 2, 'vi'), '80.000đ/người')
  assert.equal(priceText({ ...s, cost_basis: 'unknown', cost_vnd: null }, 2, 'vi'), 'Chưa rõ giá')
  assert.equal(priceText(s, 2, 'vi'), 'Miễn phí')
  for (const basis of ['listed', 'free', 'level', 'unknown'] as const) assert.ok(priceText({ ...s, cost_basis: basis }, 2, 'en'))
  assert.equal(priceText({ ...s, cost_basis: 'listed', cost_vnd: 160000 }, 2, 'en'), '80,000 VND per person')
})

test('every price level reads as an estimate', () => {
  for (const price_level of ['binh_dan', 'vua', 'thoai_mai']) {
    const stop: StopFacts = { ...s, cost_basis: 'level', price_level, cost_vnd: 100000 }
    assert.match(priceText(stop, 2, 'vi'), /khoảng/)
    assert.match(priceText(stop, 2, 'en'), /about/)
  }
})

test('English levels keep the limits of the levels', () => {
  const en = (price_level: string, cost_vnd: number | null) => priceText({ ...s, cost_basis: 'level', price_level, cost_vnd }, 2, 'en')
  assert.equal(en('binh_dan', 100000), 'Budget, under about 60,000 VND per person')
  assert.equal(en('thoai_mai', 800000), 'Upscale, over about 300,000 VND per person')
  assert.equal(en('thoai_mai', null), 'Upscale, over about 300,000 VND per person')
})

test('a drink or a snack names its own estimate, not the range of a meal', () => {
  const at = (price_level: string, cost_vnd: number) => priceText({ ...s, cost_basis: 'level', price_level, cost_vnd }, 2, 'vi')
  assert.equal(at('thoai_mai', 200000), 'Thoải mái, khoảng 100.000đ/người')
  assert.equal(at('vua', 120000), 'Vừa phải, khoảng 60.000đ/người')
  assert.equal(at('binh_dan', 60000), 'Bình dân, khoảng dưới 60 nghìn/người')
})

test('a price nobody knows is never a number', () => {
  assert.equal(priceText({ ...s, cost_basis: 'listed', cost_vnd: null }, 2, 'vi'), 'Chưa rõ giá')
  assert.equal(priceText({ ...s, cost_basis: 'level', price_level: null, cost_vnd: 300000 }, 2, 'vi'), 'Chưa rõ giá')
  assert.equal(priceText({ ...s, cost_basis: 'listed', cost_vnd: 0 }, 2, 'vi'), 'Miễn phí') // an old free time slot
})

test('trust labels', () => {
  assert.equal(trustText({ ...s, trust: 'community', people_count: 11 }, 'vi'), 'Có 11 người kể')
  assert.equal(trustText({ ...s, trust: 'verified' }, 'vi'), 'Đã xác minh')
  assert.equal(trustText({ ...s, trust: 'recheck', people_count: 3 }, 'vi'), 'Cần kiểm lại')
  assert.equal(trustText({ ...s, trust: 'simulated' }, 'vi'), 'Dữ liệu mẫu')
  assert.equal(trustText({ ...s, trust: 'community', people_count: null }, 'vi'), 'Cần kiểm lại') // the stories were withdrawn
  assert.equal(trustText({ ...s, trust: 'community', people_count: 0 }, 'vi'), 'Theo bản đồ mở, chưa có người kể')
  assert.equal(trustText({ ...s, trust: 'community', people_count: 1 }, 'en'), '1 person told us about it')
})

test('a card from a guest or an old conversation may lack every fact', () => {
  const old = {} as StopFacts
  for (const locale of ['vi', 'en'] as const) {
    assert.doesNotMatch(priceText(old, 1, locale), /0/)
    assert.equal(reasonsText(undefined, locale), '')
    assert.equal(cautionText(null, locale), '')
  }
  assert.equal(priceText(old, 1, 'vi'), 'Chưa rõ giá')
  assert.equal(trustText(old, 'vi'), 'Cần kiểm lại')
})

test('reasons and the caution carry their label', () => {
  const reason = (vi: string) => ({ code: 'kk:x', vi, en: `${vi} en`, source: 'ke' as const })
  assert.equal(reasonsText([reason('A'), reason('B')], 'vi'), 'Hợp vì: A. B')
  assert.equal(cautionText(reason('C'), 'en'), 'Note: C en')
})

test('a plan counts its stops per trust label', () => {
  const stops: StopFacts[] = [
    { ...s, trust: 'community', people_count: 11 }, { ...s, trust: 'verified' }, { ...s, trust: 'community', people_count: 1 },
    { ...s, trust: 'community', people_count: null }, { ...s, trust: 'community', people_count: 2 }, { ...s, trust: 'simulated' },
  ]
  assert.equal(trustCounts(stops.slice(0, 3).concat(stops[4]), 'vi'), '1 đã xác minh, 3 có người kể')
  assert.equal(trustCounts(stops, 'vi'), '1 đã xác minh, 3 có người kể, 1 cần kiểm lại, 1 dữ liệu mẫu')
  assert.equal(trustCounts(stops, 'en'), '1 verified, 3 with visitor stories, 1 to recheck, 1 sample data')
})

test('a total says what it leaves out', () => {
  assert.equal(totalText({ vnd: 600000, estimated: true, unknown: 1 }, 'vi'), 'ước tính 600.000đ cả nhóm, chưa gồm 1 điểm chưa rõ giá')
  assert.equal(totalText({ vnd: 600000, estimated: false, unknown: 0 }, 'vi'), '600.000đ cả nhóm')
  assert.equal(totalText({ vnd: 600000, estimated: true, unknown: 2 }, 'en'), 'estimated 600,000 VND for the group, not including 2 stops with unknown prices')
  for (const locale of ['vi', 'en'] as const) assert.doesNotMatch(totalText({ vnd: 0, estimated: false, unknown: 3 }, locale), /0|free|miễn phí/i)
  assert.equal(totalText({ vnd: 0, estimated: false, unknown: 0 }, 'vi'), 'miễn phí')
  assert.equal(tripTotal({ estimated_cost_vnd: 0, cost_estimated: false, unknown_price_count: 2 }, 'vi'), 'chưa rõ giá')
})

test('a proposal names a free visit by its stop and a time slot by its slot', () => {
  const free = proposalStop({ id: 'stop-1', experience_id: null, slot_id: null })
  const slot = proposalStop({ id: 'stop-2', experience_id: 'exp', slot_id: 'slot' })
  assert.deepEqual(free, { stop_id: 'stop-1' })
  assert.deepEqual(slot, { experience_id: 'exp', slot_id: 'slot' })
  assert.deepEqual([proposalKey(free), proposalKey(slot)], ['stop-1', 'exp:slot'])
})

test('the view everyone gets does not wipe the notes of the owner', () => {
  const reason = { code: 'ai:cap_doi', vi: 'Người kể hay đi cặp đôi', en: 'How visitors went: couple', source: 'ke' as const }
  const notes = { taste_reasons: [reason], taste_caution: { ...reason, code: 'ngai:on' }, diet_note: 'Hỏi lại quán trước khi gọi món.' }
  const none = { taste_reasons: [], taste_caution: null, diet_note: null }
  const stop = (id: string, poi: string, cost_vnd: number, rest: typeof notes | typeof none) => ({ id, poi: { id: poi }, cost_vnd, ...rest })
  const current = [stop('kept', 'p1', 1, notes), stop('removed', 'p2', 1, notes), stop('swapped', 'p3', 1, notes)]
  const next = [stop('new', 'p4', 2, none), stop('kept', 'p1', 2, none), stop('swapped', 'p5', 2, none)]
  assert.deepEqual(keepOwnerNotes(next, current), [
    stop('new', 'p4', 2, none), stop('kept', 'p1', 2, notes),
    stop('swapped', 'p5', 2, none), // a replan put another place in the same stop
  ])
})

test('a multi-day price is a reference price and 0 is never free', () => {
  assert.deepEqual([30_000, 0, null].map((vnd) => ticketText(vnd, 'vi')), ['30.000đ/người', 'Miễn phí', null])
  assert.equal(ticketText(30_000, 'en'), '30,000 VND per person')
  assert.equal(referencePrice(0, 'tham-quan', 'vi'), 'Chưa rõ giá vé')
  assert.equal(referencePrice(45000, 'an-uong', 'vi'), '45.000đ (giá tham khảo, chưa kiểm)')
  assert.equal(referencePrice(0, 'an-uong', 'vi'), 'Chưa rõ giá')
  assert.equal(referencePrice(0, 'tham-quan', 'en'), 'Ticket price unknown')
  assert.equal(referencePrice(45000, 'an-uong', 'en'), '45,000 VND (reference price, not checked)')
  assert.equal(referencePrice(45000, 'an-uong', 'vi', false), '45.000đ') // in a table that carries the note once
})

test('a multi-day total counts the stops and the stay it leaves out', () => {
  const plan = (total_cost: number, costs: number[], stay: number | null = null) =>
    ({ total_cost, stay_place_id: stay, days: [{ stops: costs.map((est_cost) => ({ est_cost })) }, { stops: [] }] })
  const places = { '7': { price: 0 }, '8': { price: 500000 } }
  assert.equal(totalText(multiDayTotal(plan(600000, [90000, 0], 7), places), 'vi'),
    'ước tính 600.000đ cả nhóm, chưa gồm 2 điểm chưa rõ giá')
  assert.equal(totalText(multiDayTotal(plan(600000, [90000], 8), places), 'vi'), 'ước tính 600.000đ cả nhóm')
  const oneDay = { ...plan(600000, [90000], 7), days: [{ stops: [{ est_cost: 90000 }] }] }
  assert.equal(totalText(multiDayTotal(oneDay, places), 'vi'), 'ước tính 600.000đ cả nhóm') // no night, so no stay is missing
  assert.equal(totalText(multiDayTotal(plan(0, [0, 0]), places), 'vi'), 'chưa rõ giá')
  assert.equal(totalText(multiDayTotal(plan(0, []), places), 'vi'), 'chưa rõ giá')
})

test('a stop of a chat trip tells free from unknown and listed from estimated', () => {
  assert.equal(stopPrice({ est_cost: 0, cost_basis: 'free' }, 'tham-quan', 'vi'), 'Miễn phí')
  assert.equal(stopPrice({ est_cost: 0, cost_basis: 'unknown' }, 'an-uong', 'vi'), 'Chưa rõ giá')
  assert.equal(stopPrice({ est_cost: 90000, cost_basis: 'level' }, 'an-uong', 'vi'), 'khoảng 90.000đ')
  assert.equal(stopPrice({ est_cost: 90000, cost_basis: 'listed' }, 'an-uong', 'en'), '90,000 VND')
  const free = { total_cost: 0, stay_place_id: null, days: [{ stops: [{ est_cost: 0, cost_basis: 'free' }] }] }
  assert.equal(totalText(multiDayTotal(free, {}), 'vi'), 'miễn phí')
})

test('a cost change is not known when a swapped stop has no price', () => {
  const plan = (...stops: [number, number][]) => ({ days: [{ stops: stops.map(([place_id, est_cost]) => ({ place_id, est_cost })) }] })
  assert.equal(deltaKnown(plan([1, 90000], [2, 0]), plan([3, 80000], [2, 0])), true)
  assert.equal(deltaKnown(plan([1, 90000]), plan([3, 0])), false)
  assert.equal(deltaKnown(plan([1, 0]), plan([3, 80000])), false)
  assert.equal(deltaKnown(plan([1, 90000], [2, 0]), plan([2, 0], [2, 0])), false) // swapped for a place already in the trip
})

test('a trip can be edited when one of its stops has a session', () => {
  assert.equal(onlyFreeVisits([{ slot_id: null }, { slot_id: null }]), true)
  assert.equal(onlyFreeVisits([{ slot_id: null }, { slot_id: 'slot' }]), false)
  assert.equal(onlyFreeVisits([]), false)
})

test('a long wait between two stops is named, the ride left out of it', () => {
  const stop = { start_time: '12:45', duration_min: 90 }
  assert.equal(freeText(stop, { start_time: '17:30' }, 12, 'vi'), 'trống khoảng 3 giờ')
  assert.equal(freeText(stop, { start_time: '16:00' }, 5, 'en'), 'about 1 h 30 min free')
  assert.equal(freeText(stop, { start_time: '15:15' }, 5, 'vi'), null)
})

test('a leg says when its distance is only an estimate', () => {
  const leg = { mode: 'xe-may', distance_km: 2.34, duration_min: 8, cost: 0 }
  assert.ok(!legText({ ...leg, measured: true }, 'vi').includes('ước tính') && !legText(leg, 'vi').includes('ước tính'))
  assert.match(legText({ ...leg, measured: false }, 'vi'), /ước tính vì chưa lấy được đường đi$/)
})

test('a room is priced by the night, as a reference and never per person', () => {
  const room = { price: 650000, price_basis: 'listed' }
  assert.equal(roomPrice(room, 'vi'), 'Giá tham khảo 650.000đ/phòng/đêm')
  assert.equal(roomPrice({ ...room, price_basis: 'level' }, 'vi'), 'Giá tham khảo khoảng 650.000đ/phòng/đêm')
  assert.equal(roomPrice(room, 'en'), 'Reference price 650,000 VND per room per night')
  for (const locale of ['vi', 'en'] as const) assert.doesNotMatch(roomPrice({ price: 0, price_basis: 'unknown' }, locale), /0|free|miễn phí/i)
})

test('a stay counts one night less than the days and two people to a room', () => {
  const room = { price: 650000, price_basis: 'listed' }
  assert.deepEqual(stayText(room, 3, 3, 'vi'), { rooms: '2 đêm, 2 phòng cho 3 người', total: 'Tiền phòng cả chuyến: 2.600.000đ' })
  assert.deepEqual(stayText({ ...room, price_basis: 'level' }, 2, 1, 'en'), { rooms: '1 night, 1 room for 1 person', total: 'Rooms for the whole trip: about 650,000 VND' })
  assert.equal(stayText({ price: 0, price_basis: 'unknown' }, 2, 2, 'vi').total, '')
  assert.deepEqual(stayText(room, 2, null, 'vi'), { rooms: '1 đêm', total: '' }) // a trip saved without a brief
  assert.deepEqual(stayText(room, 1, 2, 'vi'), { rooms: '', total: '' })
})

test('the note on unchecked prices looks at the stay too, when there is a night', () => {
  const trip = (days: number) => ({ stay_place_id: 7, days: Array.from({ length: days }, () => ({ stops: [{ est_cost: 9, cost_basis: 'listed' }] })) })
  assert.equal(unchecked(trip(2), { 7: { price: 5, price_basis: 'level' } }), false)
  assert.equal(unchecked(trip(2), { 7: { price: 5 } }), true)
  assert.equal(unchecked(trip(1), { 7: { price: 5 } }), false)
  assert.equal(unchecked({ stay_place_id: null, days: [{ stops: [{ est_cost: 9 }] }] }, {}), true)
})
