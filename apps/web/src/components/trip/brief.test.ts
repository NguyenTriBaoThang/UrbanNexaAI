import assert from 'node:assert/strict'
import test from 'node:test'
import { readBrief } from './brief.ts'

const found = (text: string) => readBrief(text).filter((p) => p.kind).map((p) => `${p.kind}:${p.text}`)

test('reads the details of a Vietnamese request', () => {
  assert.deepEqual(found('Sài Gòn 2 ngày, 3 triệu, 2 người, thích cafe và lịch sử'),
    ['days:2 ngày', 'budget:3 triệu', 'people:2 người', 'food:cafe', 'culture:lịch sử'])
  assert.deepEqual(found('Lập lịch 2 người ngày mai từ 9h đến 15h ngân sách 600k đi xe máy'),
    ['people:2 người', 'days:ngày mai', 'time:từ 9h đến 15h', 'budget:600k', 'move:xe máy'])
})

test('reads the details of an English request', () => {
  assert.deepEqual(found('2 people tomorrow 09:00-15:00, 600k, coffee and culture'),
    ['people:2 people', 'days:tomorrow', 'time:09:00-15:00', 'budget:600k', 'food:coffee', 'culture:culture'])
})

test('keeps every character and ignores words that only contain a match', () => {
  const text = 'Party start 12khz, phường Bến Nghé'
  assert.equal(readBrief(text).map((p) => p.text).join(''), text)
  assert.deepEqual(found(text), [])
  assert.deepEqual(readBrief(''), [])
})
