import test from 'node:test'
import assert from 'node:assert/strict'
import { draftKey, dropGuestDraft, dropHandOver, handOver, pickDraft } from './draftStore'

/** One browser tab. Entering reads twice, as StrictMode does, and only then runs the effects. */
function tab(saved: Record<string, string> = {}) {
  const data = new Map(Object.entries(saved))
  const store = {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => { data.set(key, value) },
    removeItem: (key: string) => { data.delete(key) },
  }
  const enter = (owner: string) => {
    const draft = pickDraft(store, owner)
    assert.equal(pickDraft(store, owner), draft)
    if (draft) store.setItem(draftKey(owner), draft)
    dropGuestDraft(store, owner)
    return draft
  }
  return { data, store, enter }
}

test('a guest who presses save finds the trip in their account, and nobody else does', () => {
  const { data, store, enter } = tab({ [draftKey('guest')]: 'couple trip' })
  handOver(store, 'couple trip')
  assert.equal(enter('a'), 'couple trip')
  assert.deepEqual([...data.keys()], [draftKey('a')])
  assert.equal(enter('guest'), null) // A signs out
  assert.equal(enter('b'), null)
  assert.equal(enter('a'), 'couple trip') // still A's own
})

test('the trip a guest wanted to save wins over an older draft of the same user', () => {
  const { store, enter } = tab({ [draftKey('a')]: 'older', [draftKey('guest')]: 'new' })
  handOver(store, 'new')
  assert.equal(enter('a'), 'new')
  assert.equal(enter('a'), 'new')
})

test('signing in without pressing save hands nothing over', () => {
  const { data, enter } = tab({ [draftKey('guest')]: 'couple trip', [draftKey('a')]: 'older' })
  assert.equal(enter('b'), null)
  assert.equal(enter('a'), 'older')
  assert.equal(data.has(draftKey('guest')), false)
})

test('a guest keeps the draft, and one who turns back from signing in takes the hand-over with them', () => {
  const { store, enter } = tab({ [draftKey('guest')]: 'couple trip' })
  handOver(store, 'couple trip')
  assert.equal(enter('guest'), 'couple trip')
  dropHandOver(store)
  assert.equal(enter('b'), null)
})
