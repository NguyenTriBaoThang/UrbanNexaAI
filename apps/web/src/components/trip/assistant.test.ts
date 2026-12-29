import { test } from 'node:test'
import assert from 'node:assert/strict'
import { apply, askToSave, dayTitle, emptySession, factEdits, factForm, keepSession, lines, openedTrip, openSession, pick, pinLocally, pinned, savedChoice, shownVersion, startTurn, stopTurn, turnBody, viewingOld, type AssistantEvent, type Brief, type Option, type Session } from './assistant.ts'

const brief: Brief = { travelers: 2, companions: 'cap_doi', date: '2027-01-02', days: 1, start: 1080, end: null, budget_vnd: null, transport: 'xe_may', vegetarian: false, plans: [{ title: 'Tối', idea: '', start: 1080 }] }
const place = (id: number, trust = true) => ({ id, name: `Chỗ ${id}`, ...(trust ? { trust: { code: 'community', vi: 'Có 3 người kể', en: '3 people' } } : {}) })
const itinerary = (...ids: number[]) => ({ stay_place_id: null, total_cost: 0, conflicts: [], summary: 'Xong', days: [{ date: '2027-01-02', rain_chance: null, legs: [], stops: ids.map((place_id) => ({ place_id, start_time: '18:00', duration_min: 60, reason: '', pinned: false, est_cost: 9 })) }] })
const option = (id: string, ...ids: number[]) => ({ id, title: id, idea: '', days: [{ title: id, idea: '' }], source: 'assistant', brief: { ...brief, note: id }, missing: [], checks: [], itinerary: itinerary(...ids), places: Object.fromEntries(ids.map((n) => [n, place(n)])) }) as unknown as Option
const follow = (session: Session, ...events: unknown[]) => (events as AssistantEvent[]).reduce(apply, session)
const step = (id: string, status: string) => ({ type: 'step', id, status, label: { vi: id, en: id } })
const twoOptions = () => follow(startTurn(emptySession(), 'tối nay đi đâu'), { type: 'understood', text: '', facts: [], brief }, { type: 'options', options: [option('A', 1, 2), option('B', 3)], notes: [], vetted: true })

test('a step is shown once and changes in place', () => {
  const { turns } = follow(startTurn(emptySession(), 'chào'), step('read', 'running'), step('find', 'running'), step('read', 'done'))
  assert.deepEqual(turns[0].steps.map(({ id, status }) => [id, status]), [['read', 'done'], ['find', 'running']])
  assert.deepEqual(stopTurn({ ...emptySession(), turns }).turns[0].steps.map(({ status }) => status), ['done', 'failed'])
})

test('two itineraries wait for a choice, a single one opens', () => {
  const session = twoOptions()
  assert.equal(session.view, 'options')
  assert.deepEqual([turnBody(session).draft, turnBody(session).brief], [undefined, brief])
  const chosen = pick(session, session.options[1])
  assert.equal(turnBody(chosen).brief?.note, 'B')
  assert.deepEqual(turnBody(chosen).draft?.days[0].stops, [{ place_id: 3, start_time: '18:00', duration_min: 60, reason: '', pinned: false }])
  assert.equal(follow(startTurn(emptySession(), 'x'), { type: 'options', options: [option('A', 1)], notes: [], vetted: true }).view, 'plan')
})

test('a new plan that fails leaves the itinerary and its brief together', () => {
  const session = twoOptions()
  const chosen = startTurn(pick(session, session.options[0]), 'đổi sang chủ nhật')
  const after = follow(chosen, { type: 'understood', text: '', facts: [], brief: { ...brief, date: '2027-01-03' } }, { type: 'error', code: 'no_plan', vi: 'Chưa có', en: 'None' })
  assert.equal(turnBody(after).brief?.date, '2027-01-02')
  assert.equal(after.turns.at(-1)?.failure?.code, 'no_plan')
})

test('a saved trip travels as its number, and a change adds a version', () => {
  const session = twoOptions()
  const saved: Session = { ...pick(session, session.options[0]), trip: { id: 7, version: 1, versions: [1], latest: 1, pins: [2] } }
  saved.plan!.saved = true
  assert.deepEqual(turnBody(saved), { trip_id: 7, pending: undefined })
  assert.equal(pinned(saved, 2), true)
  const changed = follow(startTurn(saved, 'đổi quán'), { type: 'itinerary', itinerary: itinerary(1, 4), places: { 1: place(1, false), 4: place(4) }, changed: [[0, 1]], version: 2, trip_id: 7 })
  assert.deepEqual(changed.trip?.versions, [1, 2])
  assert.equal(changed.plan?.places[1].trust?.vi, 'Có 3 người kể')
  assert.deepEqual(lines(changed).at(-1), { role: 'ai', text: 'Xong' })
})

test('pins of an unsaved itinerary stay in it', () => {
  const session = twoOptions()
  const chosen = pinLocally(pick(session, session.options[0]), 2, true)
  assert.deepEqual([pinned(chosen, 1), pinned(chosen, 2), turnBody(chosen).draft?.days[0].stops[1].pinned], [false, true, true])
})

test('only corrected facts are sent, and a night out may end after midnight', () => {
  const form = factForm(brief)
  assert.deepEqual(factEdits(form, form), {})
  assert.deepEqual(factEdits(form, { ...form, end: '01:00', travelers: '4' }), { end: 1500, travelers: 4 })
  assert.deepEqual(factEdits({ ...form, budget: '500000' }, { ...form, budget: '' }), { budget_vnd: null })
})

test('what a guest had on screen moves to the account, once', () => {
  const data = new Map<string, string>()
  const store = { getItem: (key: string) => data.get(key) ?? null, setItem: (key: string, value: string) => void data.set(key, value), removeItem: (key: string) => void data.delete(key) }
  const session = twoOptions()
  keepSession(store, 'guest', pick(session, session.options[0]))
  assert.equal(openSession(store, 'u1').save, false)
  askToSave(store)
  const opened = openSession(store, 'u1')
  assert.deepEqual([opened.save, opened.session.plan?.option], [true, 'A'])
  keepSession(store, 'u1', opened.session)
  assert.equal(openSession(store, 'u2').session.turns.length, 0)
  data.set('assistant:v1:u1', '{broken')
  assert.equal(openSession(store, 'u1').session.turns.length, 0)
})

test('saving gives the choice a trip number, and an older version is recognised', () => {
  const chosen = twoOptions()
  const saved = savedChoice(pick(chosen, chosen.options[0]), { trip_id: 7, version: 1, pinned_place_ids: [2], itinerary: itinerary(1, 2) as never, places: {} })
  assert.deepEqual(turnBody(saved), { trip_id: 7, pending: undefined })
  assert.equal(viewingOld(saved), false)

  const view = (version: number) => ({ trip_id: 7, version, versions: [1, 2], pinned_place_ids: [], trip: {}, itinerary: itinerary(1), places: {} }) as never
  const opened = openedTrip(view(2), [{ role: 'user', text: 'tối nay', version: null }, { role: 'ai', text: 'Đây', version: 1 }, { role: 'ai', text: 'Đã đổi', version: 2 }])
  assert.deepEqual(opened.turns.map(({ user, text }) => [user, text]), [['tối nay', 'Đây\n\nĐã đổi']])
  assert.equal(viewingOld(opened), false)
  assert.equal(viewingOld(shownVersion(opened, view(1))), true)
})

test('a day is numbered once, also in a trip saved earlier', () => {
  assert.deepEqual(['Ngày 1: Hương vị Bắc', 'Day 2 - Old town', 'Ngày 8 tháng 3', 'Ngày 1:'].map(dayTitle), ['Hương vị Bắc', 'Old town', 'Ngày 8 tháng 3', ''])
  const view = { trip_id: 7, version: 1, versions: [1], pinned_place_ids: [], trip: { brief: { ...brief, plans: [{ title: 'Ngày 1: Phố cũ', idea: '', start: 540 }] } }, itinerary: itinerary(1), places: {} } as never
  assert.equal(openedTrip(view, []).plan?.days[0].title, 'Phố cũ')
})

test('the hotels and the brief change only when the event carries them', () => {
  const trip = { ...option('A', 1), stays: [place(90), place(91)] }
  const opened = follow(startTurn(emptySession(), 'đi 2 ngày'), { type: 'options', options: [trip], notes: [], vetted: true })
  assert.deepEqual(opened.plan?.stays?.map(({ id }) => id), [90, 91])
  const event = { type: 'itinerary', itinerary: { ...itinerary(1), stay_place_id: 90 }, places: { 1: place(1), 90: place(90) } }
  const kept = follow(opened, event)
  assert.deepEqual([kept.plan?.stays?.length, kept.plan?.brief?.note, turnBody(kept).draft?.stay_place_id], [2, 'A', 90])
  const none = follow(kept, { ...event, itinerary: itinerary(1), stays: [], brief: { ...brief, stay: 'have' } })
  assert.deepEqual([none.plan?.stays, turnBody(none).brief?.stay, none.heard?.stay, turnBody(none).draft?.stay_place_id], [[], 'have', 'have', null])
  const saved = savedChoice(kept, { trip_id: 7, version: 1, pinned_place_ids: [], itinerary: itinerary(1) as never, places: {} })
  assert.equal(saved.plan?.stays?.length, 2)
  const dearer = follow(kept, { ...event, itinerary: { ...event.itinerary, total_cost: event.itinerary.total_cost + 1 } })
  assert.deepEqual(dearer.plan?.stays, []) // the other rooms may no longer fit
})

test('a session kept by this tab before hotels existed still opens and changes', () => {
  const old = JSON.parse(JSON.stringify(pick(twoOptions(), option('A', 1)))) as Session
  assert.equal('stays' in old.plan!, false)
  const store = { getItem: () => JSON.stringify(old), setItem: () => undefined, removeItem: () => undefined }
  const after = follow(openSession(store, 'guest').session, { type: 'itinerary', itinerary: itinerary(1), places: { 1: place(1) } })
  assert.deepEqual([after.plan?.stays, after.plan?.brief?.note], [undefined, 'A'])
})
