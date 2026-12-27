/** Where a trip draft lives in this browser tab, and how a guest's draft reaches the account they sign in to. */
type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>

export const draftKey = (owner: string) => `local-explorer:journey:v1:${owner}`
const HAND_OVER = draftKey('hand-over')

/** Only for a guest who pressed save: the next account in this tab gets this trip, once. */
export const handOver = (store: Store, draft: string) => store.setItem(HAND_OVER, draft)
export const dropHandOver = (store: Store) => store.removeItem(HAND_OVER)

/** Reads only, because StrictMode asks twice. The trip a guest wanted to save wins over the user's older draft. */
export const pickDraft = (store: Store, owner: string): string | null =>
  (owner === 'guest' ? null : store.getItem(HAND_OVER)) || store.getItem(draftKey(owner))

/** After somebody has signed in: what the guest chose must not wait for the next person. */
export function dropGuestDraft(store: Store, owner: string) {
  if (owner === 'guest') return
  dropHandOver(store)
  store.removeItem(draftKey('guest'))
}

/** The browser may refuse storage. The trip then lives in memory only. */
export function withTabStore<T>(use: (store: Store) => T): T | null {
  try { return use(sessionStorage) } catch { return null }
}
