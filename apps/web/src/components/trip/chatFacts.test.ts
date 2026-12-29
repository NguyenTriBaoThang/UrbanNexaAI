import test from 'node:test'
import assert from 'node:assert/strict'
import type { StructuredTripRequest } from '../../api/m3m5'
import { ASK_LIMIT, chatError, editFacts, isMultiDayBrief, isPreview, liveCards, readAsk, understood } from './chatFacts'

const request: StructuredTripRequest = {
  origin: { latitude: 10.7769, longitude: 106.7009 }, destination: { latitude: 10.7769, longitude: 106.7009 },
  start_at: '2026-12-26T18:00:00+07:00', end_at: '2026-12-26T15:00:00Z', group_size: 2, budget_vnd: 600000, travel_mode: 'motorcycle',
  taste: { companions: 'cap_doi', likes: ['ca_phe', 'handicraft'], identity: null, vibe: [], avoid: ['on'], vegetarian: true, pace: 'vua' },
  must_visit_poi_ids: ['a'], prefer_poi_ids: ['a', 'b'], excluded_poi_ids: ['c', 'x', 'y'],
}
const names: Record<string, string> = { a: 'Quán A', b: 'Quán B', c: 'Quán C' }
const words = (locale: 'vi' | 'en') => ({
  locale, place: (id: string) => names[id], taste: (group: string, code: string) => `${group}:${code}`,
  t: (key: string, params?: Record<string, string | number>) => key + (params ? JSON.stringify(params) : ''),
})

test('a question in the link is plain text of a length the chat takes', () => {
  assert.equal(readAsk(new URLSearchParams('ask=' + encodeURIComponent('  <b>Quán A</b> có gì?  '))), '<b>Quán A</b> có gì?')
  assert.equal(readAsk(new URLSearchParams('prompt=x')), '')
  assert.equal(readAsk(new URLSearchParams('ask=' + 'a'.repeat(5000))).length, ASK_LIMIT)
})

test('what was understood names the day, hours, people, budget, taste and places', () => {
  const facts = understood(request, words('vi'))
  const value = (label: string) => facts.find((fact) => fact.label === label)?.value
  assert.match(value('planner.dateLabel')!, /26/)
  assert.equal(value('ask.hours'), '18:00 đến 22:00') // Vietnam time, whatever offset the API sent
  assert.equal(value('ask.group'), 'ask.people{"count":2}')
  assert.equal(value('ask.budget'), '600.000đ')
  assert.equal(value('planner.companions'), 'ai:cap_doi')
  assert.equal(value('planner.likes'), 'gu:ca_phe, gu:handicraft')
  assert.equal(value('planner.avoid'), 'ngai:on')
  assert.ok(facts.some((fact) => fact.value === 'planner.vegetarian'))
  assert.equal(value('ask.wanted'), 'Quán A, Quán B')
  assert.equal(value('ask.leftOut'), 'Quán C, ask.unnamed{"count":2}') // an id is never shown
})

test('nothing is said about what the visitor did not say', () => {
  const facts = understood({ ...request, taste: null, must_visit_poi_ids: undefined, prefer_poi_ids: undefined, excluded_poi_ids: undefined }, words('en'))
  assert.deepEqual(facts.map((fact) => fact.label), ['planner.dateLabel', 'ask.hours', 'ask.group', 'ask.budget'])
  assert.equal(facts[1].value, '18:00 to 22:00')
})

test('a change says its cost and delay in words, never a code', () => {
  const diff = { cost_delta_vnd: -50000, travel_delta_sec: 0, added_poi_ids: [], removed_poi_ids: [], preserved_booked_slot_ids: [], reasons: ['DELAY_30M', 'PENDING_USER_CONFIRMATION', 'NEW_CODE'] }
  const { t } = words('vi')
  assert.deepEqual(editFacts(diff, 'vi', t), ['ask.costLess{"amount":"50.000đ"}', 'ask.delayed{"minutes":"30"}'])
  assert.deepEqual(editFacts({ ...diff, cost_delta_vnd: 50000, reasons: ['USER_EDIT_PREVIEW'] }, 'en', t), ['ask.costMore{"amount":"50,000 VND"}'])
  assert.deepEqual(editFacts({ ...diff, cost_delta_vnd: null, reasons: [] }, 'vi', t), []) // unknown is not 0
  assert.deepEqual(editFacts({ ...diff, cost_delta_vnd: 0, reasons: [] }, 'vi', t), ['ask.costSame'])
})

test('plans of a change can be saved only after it is confirmed', () => {
  assert.equal(isPreview({ requires_edit_confirmation: true }, undefined), true)
  assert.equal(isPreview({ requires_edit_confirmation: true }, 'cancelled'), true)
  assert.equal(isPreview({ requires_edit_confirmation: true }, 'applied'), false)
  assert.equal(isPreview({ requires_edit_confirmation: false }, undefined), false)
})

const plans = (id: string, revision = 1) => ({ id, response: { request_revision: revision, requires_edit_confirmation: false, plan_previews: [{}], structured_request: request } })
const change = (id: string, revision: number) => ({ id, response: { ...plans(id, revision).response, requires_edit_confirmation: true } })
const talk = (id: string, revision: number) => ({ id, response: { ...plans(id, revision).response, plan_previews: [] } })

test('only the change that waits can be answered', () => {
  assert.deepEqual(liveCards([plans('1'), change('2', 1)], {}), { edit: '2', plans: '1', older: [] }) // the current plan can still be saved
  assert.equal(liveCards([plans('1'), change('2', 1), plans('3', 1)], {}).edit, '2') // a question leaves it waiting
  assert.equal(liveCards([plans('1'), change('2', 1), change('3', 2)], {}).edit, '3')
  assert.equal(liveCards([plans('1'), change('2', 1), talk('3', 2)], {}).edit, undefined) // "giữ như cũ" was typed
  assert.equal(liveCards([plans('1'), change('2', 1), talk('3', 2), change('4', 2)], {}).edit, '4')
  assert.equal(liveCards([plans('1'), change('2', 1)], { 2: { done: 'cancelled' } }).edit, undefined)
  assert.equal(liveCards([plans('1'), change('2', 1)], { 2: { error: 'ask.sessionChanged' } }).edit, undefined) // the API has dropped it
  assert.equal(liveCards([plans('1'), change('2', 1)], { 2: { error: 'ask.failed' } }).edit, '2')
  assert.equal(liveCards([plans('1'), change('2', 1), { id: '3' }], {}).edit, '2') // no answer yet, or a failed one
})

test('only the newest settled plans can be saved', () => {
  assert.equal(liveCards([plans('1'), plans('2', 2), talk('3', 2)], {}).plans, '2')
  assert.equal(liveCards([plans('1'), change('2', 1)], { 2: { done: 'cancelled' } }).plans, '1')
  assert.equal(liveCards([plans('1'), change('2', 1)], { 2: { done: 'applied', after: '2' } }).plans, '2')
  // A question on the way repeats the old plans. The change applied after it is newer.
  assert.equal(liveCards([plans('1'), change('2', 1), plans('3', 1)], { 2: { done: 'applied', after: '3' } }).plans, '2')
  assert.equal(liveCards([plans('1'), change('2', 1), plans('3', 1), plans('4', 2)], { 2: { done: 'applied', after: '3' } }).plans, '4')
  assert.deepEqual(liveCards([{ id: '1' }], {}), { edit: undefined, plans: undefined, older: [] })
})

test('plans are called older only when newer ones can be saved', () => {
  // A question back ("ngày 31/2") repeats the plans with no request, so that card has nothing to save, but it is not old.
  const asksBack = (id: string) => ({ id, response: { ...plans(id).response, structured_request: null } })
  assert.deepEqual(liveCards([plans('1'), asksBack('2')], {}), { edit: undefined, plans: '1', older: [] })
  assert.deepEqual(liveCards([plans('1'), asksBack('2'), plans('3', 2)], {}).older, ['1', '2'])
  assert.deepEqual(liveCards([plans('1'), change('2', 1), plans('3', 1)], { 2: { done: 'applied', after: '3' } }).older, ['1', '3'])
  assert.deepEqual(liveCards([asksBack('1')], {}).older, [])
})

test('an error is told by its status, for both kinds of request', () => {
  assert.equal(chatError('edit', { status: 409 }), 'ask.editOutdated')
  assert.equal(chatError('edit', { status: 409, code: 'SLOT_UNAVAILABLE' }), 'ask.sessionChanged')
  assert.equal(chatError('save', { response: { status: 409 } }), 'ask.planOutdated')
  assert.equal(chatError('save', { response: { status: 422 } }), 'ask.planOutdated')
  assert.equal(chatError('save', { response: { status: 403 } }), 'planner.notAllowed')
  assert.equal(chatError('save', new Error('x')), 'planner.saveFailed')
  assert.equal(chatError('send', { status: 429 }), 'ask.tooFast')
  for (const kind of ['send', 'edit'] as const) assert.equal(chatError(kind, new Error('x')), 'ask.failed')
  for (const kind of ['send', 'edit', 'save'] as const) assert.equal(chatError(kind, { status: 401 }), 'ask.signedOut')
})

test('routes explicit multi-day briefs and leaves dates and weather in Concierge', () => {
  for (const text of ['Sài Gòn 2 ngày, 3 triệu, 2 người, thích cafe và lịch sử', 'Plan a two-day trip', 'TP.HCM 3 ngày 2 đêm']) {
    assert.equal(isMultiDayBrief(text), true, text)
  }
  for (const text of ['Đi 2 người ngày 21/12', 'Thứ 2 ngày 21/12 đi Sài Gòn', 'Sài Gòn 1 ngày', 'Weather in 3 days', 'Lập lịch 2 ngày nữa']) {
    assert.equal(isMultiDayBrief(text), false, text)
  }
})
