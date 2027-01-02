import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import { parseSSE } from './sse.ts'

describe('parseSSE', () => {
  it('handles CRLF even when the final line ending is split across chunks', () => {
    const first = parseSSE('data: {"type":"answer"}\r\n\r')
    assert.deepEqual(first.events, [])
    const result = parseSSE(first.rest + '\ndata: {"type":"done"}\n\n')
    assert.deepEqual(result.events, [{ type: 'answer' }, { type: 'done' }])
    assert.equal(result.rest, '')
  })

  it('tách sự kiện hoàn chỉnh và giữ phần dở dang', () => {
    const { events, rest } = parseSSE('data: {"type":"thinking","text":"a"}\n\ndata: {"type":"er')
    assert.deepEqual(events, [{ type: 'thinking', text: 'a' }])
    assert.deepEqual(rest, 'data: {"type":"er')
  })

  it('ghép tiếp phần còn lại ở lần đọc sau', () => {
    const first = parseSSE('data: {"a":')
    const second = parseSSE(first.rest + '1}\n\n')
    assert.deepEqual(second.events, [{ a: 1 }])
    assert.deepEqual(second.rest, '')
  })
})
