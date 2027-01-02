import { test } from 'node:test'
import assert from 'node:assert/strict'
import { emptySession, type Plan, type Session } from './assistant.ts'
import { budgetVoice, nearestVoice, replyVoice, speechText, voiceIntent, voiceStop } from './voice.ts'
import { voiceTurn } from './voiceTurn.ts'

const plan = {
  saved: true, brief: { budget_vnd: 3000000 }, places: {
    1: { name: 'First', lat: 10.77, lon: 106.69 }, 2: { name: 'Second', lat: 10.78, lon: 106.7 },
  },
  itinerary: { total_cost: 2000000, days: [{ date: '2027-01-02', stops: [
    { place_id: 1, start_time: '10:00', duration_min: 60, est_cost: 1000000, cost_basis: 'listed' },
    { place_id: 2, start_time: '14:00', est_cost: 1000000, cost_basis: 'listed' },
  ] }] },
} as unknown as Plan

test('commands are whole utterances in both languages', () => {
  assert.deepEqual(voiceIntent('Tôi đến trễ 30 phút.'), { kind: 'disruption', change: { kind: 'late', minutes: 30 } })
  assert.equal(voiceIntent('I am 241 minutes late').kind, 'invalid')
  assert.deepEqual(voiceIntent('Tôi trễ mười lăm phút.'), { kind: 'disruption', change: { kind: 'late', minutes: 15 } })
  assert.deepEqual(voiceIntent('I am thirty minutes late.'), { kind: 'disruption', change: { kind: 'late', minutes: 30 } })
  assert.deepEqual(voiceIntent('Trời đang mưa!'), { kind: 'disruption', change: { kind: 'rain' } })
  assert.deepEqual(voiceIntent('Chọn phương án hai.'), { kind: 'select', index: 1 })
  assert.deepEqual(voiceIntent('Choose option 4'), { kind: 'select', index: 3 })
  assert.equal(voiceIntent('Tôi đồng ý.').kind, 'confirm')
  assert.equal(voiceIntent('I do not confirm').kind, 'message')
  assert.equal(voiceIntent('không xác nhận').kind, 'message')
  assert.equal(voiceIntent('Trời không mưa!').kind, 'message')
  assert.equal(voiceIntent('Chọn phương án hay').kind, 'invalid')
  assert.equal(voiceIntent('Dừng nghe').kind, 'stop')
  assert.equal(voiceIntent('Dừng trò chuyện.').kind, 'stop')
  assert.equal(voiceIntent('Sừng trò chuyện.').kind, 'stop')
  assert.equal(voiceIntent('Tắt giọng nói.').kind, 'stop')
  assert.equal(voiceIntent('Tự nghe.').kind, 'stop')
  assert.equal(voiceIntent('Tôi muốn tự nghe.').kind, 'message')
  assert.equal(voiceIntent('Điểm gần tôi').kind, 'nearby')
})

test('use the Vietnam clock or an explicit selection and never wrap to a past stop', () => {
  assert.equal(voiceStop(plan, null, false, new Date('2027-01-02T03:15:00Z'))?.place.name, 'First')
  assert.equal(voiceStop(plan, null, true, new Date('2027-01-02T03:15:00Z'))?.place.name, 'Second')
  assert.equal(voiceStop(plan, null, true, new Date('2027-01-02T05:30:00Z'))?.place.name, 'Second')
  assert.equal(voiceStop(plan, null, true, new Date('2027-01-03T05:30:00Z')), undefined)
  assert.equal(voiceStop(plan, { day: 0, stop: 0 }, false)?.place.name, 'First')
  assert.equal(voiceStop(plan, { day: 0, stop: 0 }, true)?.place.name, 'Second')
  const pos = { coords: { latitude: 10.78, longitude: 106.7001, accuracy: 10 } } as GeolocationPosition
  assert.match(nearestVoice(plan, pos, true), /Second.*11 meters/)
})

test('costs stay conditional, answers are plain text and bounded', () => {
  assert.match(budgetVoice(plan, true, 3000000), /remainder 1,000,000/)
  assert.match(budgetVoice(plan, true, 1200000), /over budget by 800,000/)
  const missing = structuredClone(plan)
  missing.itinerary.days[0].stops[0].est_cost = 0
  assert.doesNotMatch(budgetVoice(missing, false, 3000000), /đồng/)
  assert.equal(speechText('[[test]] https://example.org/3'), 'test')
  assert.ok(speechText('speech '.repeat(120)).length <= 420)
  assert.equal(replyVoice({ ...emptySession(), turns: [{ id: 1, user: 'Hi', steps: [], questions: [{ text: 'When?', options: [] }] }] }, true), 'When?')
})

function fixture() {
  const session: Session = { ...emptySession(), plan, view: 'plan', trip: { id: 1, latest: 2, version: 2, pins: [], versions: [1, 2] } }
  const actions: unknown[] = []
  const ctx: Parameters<typeof voiceTurn>[1] = {
    en: true, session, current: () => session, selected: { day: 0, stop: 1 }, proposal: null,
    async disrupt(d) { actions.push(d); return { proposal_id: 5, no_feasible: ['NEW_CONFLICT'] } },
    async send(text) { actions.push(text) }, confirm() { return undefined }, choose() {}, dismiss() {},
    async apply(i) { actions.push(i); return true },
  }
  return { ctx, actions }
}

test('delays target a selected stop, rain the whole day, both preview only', async () => {
  const { ctx, actions } = fixture()
  await voiceTurn("I'm 20 minutes late", ctx)
  await voiceTurn('Trời mưa rồi', ctx)
  assert.deepEqual(actions, [{ kind: 'late', minutes: 20, day_index: 0, stop_index: 1 }, { kind: 'rain', day_index: 0 }])
  ctx.session.trip!.latest++
  await voiceTurn('This place is closed', ctx)
  assert.equal(actions.length, 2)
})

test('approval cannot carry over to another itinerary or trigger on its own', async () => {
  const { ctx, actions } = fixture()
  const r = await voiceTurn('Please add one person', ctx)
  assert.ok(r.approve)
  await voiceTurn('I confirm', ctx)
  assert.deepEqual(actions, [])
  ctx.current = () => emptySession()
  await r.approve()
  assert.deepEqual(actions, [])
})

test('choosing a disruption proposal requires a separate explicit approval', async () => {
  const { ctx, actions } = fixture()
  ctx.proposal = { proposal_id: 8, options: [{ ...plan, title: 'Move later' }] } as typeof ctx.proposal
  const result = await voiceTurn('Chọn phương án một', ctx)
  assert.deepEqual(actions, [])
  await result.approve!()
  assert.deepEqual(actions, [0])
})
