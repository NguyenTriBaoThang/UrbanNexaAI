import assert from 'node:assert/strict'
import { test } from 'node:test'
import { Utterance } from './voiceCapture.ts'

test('quiet speech above room noise ends on a pause and is amplified for transcription', () => {
  const clip = new Utterance(48000)
  const room = new Float32Array(480).fill(.0002)
  const quiet = new Float32Array(480).fill(.003)
  for (let i = 0; i < 50; i++) assert.equal(clip.append(room), 'continue')
  for (let i = 0; i < 70; i++) assert.equal(clip.append(quiet), 'continue')
  for (let i = 0; i < 120; i++) assert.equal(clip.append(room), 'continue')
  assert.equal(clip.append(room), 'done')
  const pcm = clip.pcm()!
  assert.equal(pcm.byteLength, 241 * 160 * 2)
  assert.ok(new DataView(pcm).getInt16(16000 * 2, true) > 2000)
})

test('manual finish uses audio already heard, without waiting for silence', () => {
  const clip = new Utterance(44100)
  assert.equal(clip.pcm(), null)
  for (let i = 0; i < 25; i++) clip.append(new Float32Array(441).fill(-.3))
  const pcm = clip.pcm()!
  assert.equal(pcm.byteLength, 8000)
  assert.ok(new DataView(pcm).getInt16(0, true) < 0)
})

test('a muted microphone cannot submit a turn', () => {
  const clip = new Utterance(16000)
  const zero = new Float32Array(160)
  for (let i = 0; i < 1200; i++) assert.equal(clip.append(zero), 'continue')
  assert.equal(clip.append(zero), 'silent')
  assert.equal(clip.pcm(), null)
})
