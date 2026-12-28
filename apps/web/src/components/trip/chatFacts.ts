/** What the chat says around its plans. No React or DOM here, so the node test can load it. */
import type { M3ConciergeResponse, StructuredTripRequest } from '../../api/m3m5'
import { moneyText } from './stopFacts'

type Locale = 'vi' | 'en'
type Translate = (key: string, params?: Record<string, string | number>) => string

/** The longest message the chat API takes. */
export const ASK_LIMIT = 1500

/** The question a link carries, for the traveller to read and send. */
export const readAsk = (params: URLSearchParams): string => (params.get('ask') ?? '').trim().slice(0, ASK_LIMIT)

/** Route explicit multi-day briefs to the trip workspace. Keep single-date questions in Concierge. */
export function isMultiDayBrief(message: string): boolean {
  const text = message.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/g, 'd')
  if (/\b(?:thoi tiet|weather|du bao|forecast)\b/.test(text)) return false
  const duration = /\b(?:[2-9]|1\d|hai|ba|bon|nam|sau|bay|two|three|four|five|six|seven)[ -]*(?:ngay|days?)\b/.exec(text)
  if (!duration || /\bthu\s*$/.test(text.slice(0, duration.index))) return false
  if (/^\s+(?:nua|truoc|sau|ago|later|from now)\b/.test(text.slice(duration.index + duration[0].length))) return false
  return /\b(?:sai gon|saigon|hcmc?|ho chi minh|ngan sach|trieu|tr|vnd|nguoi|khach|lich|chuyen di|du lich|dem|plan|itinerary|trip|budget|people|nights?)\b/.test(text)
}

/** What the chat read out of the messages. It reads by rules and can be wrong, so the traveller must be able to see it. */
export function understood(request: StructuredTripRequest, { locale, t, taste, place }: {
  locale: Locale
  t: Translate
  taste: (group: string, code: string) => string
  /** Undefined while the name is not known. */
  place: (id: string) => string | undefined
}): { label: string; value: string }[] {
  const when = (iso: string, options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat(locale === 'en' ? 'en-GB' : 'vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', ...options }).format(new Date(iso))
  const time = (iso: string) => when(iso, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
  const codes = (group: string, list: (string | null | undefined)[] = []) => list.flatMap((code) => code ? taste(group, code) : []).join(', ')
  const places = (ids: string[] = []) => {
    const names = [...new Set(ids)].map(place)
    const unnamed = names.filter((name) => !name).length
    return [...names.filter(Boolean), ...(unnamed ? [t('ask.unnamed', { count: unnamed })] : [])].join(', ')
  }
  const said = request.taste
  return [
    { label: t('planner.dateLabel'), value: when(request.start_at, { weekday: 'short', day: '2-digit', month: '2-digit' }) },
    { label: t('ask.hours'), value: `${time(request.start_at)} ${locale === 'en' ? 'to' : 'đến'} ${time(request.end_at)}` },
    { label: t('ask.group'), value: t(request.group_size === 1 ? 'ask.onePerson' : 'ask.people', { count: request.group_size }) },
    { label: t('ask.budget'), value: moneyText(request.budget_vnd, locale) },
    { label: t('planner.companions'), value: codes('ai', [said?.companions]) },
    { label: t('planner.likes'), value: codes('gu', said?.likes) },
    { label: t('planner.vibe'), value: codes('kk', said?.vibe) },
    { label: t('planner.avoid'), value: codes('ngai', said?.avoid) },
    { label: t('planner.diet'), value: said?.vegetarian ? t('planner.vegetarian') : '' },
    { label: t('planner.identity'), value: codes('la', [said?.identity]) },
    { label: t('ask.wanted'), value: places([...request.must_visit_poi_ids ?? [], ...request.prefer_poi_ids ?? []]) },
    { label: t('ask.leftOut'), value: places(request.excluded_poi_ids) },
  ].filter((fact) => fact.value)
}

/** A change in words. The API's reasons are codes, and one without words here is left out. */
export function editFacts(diff: NonNullable<M3ConciergeResponse['edit_diff_preview']>, locale: Locale, t: Translate): string[] {
  const { cost_delta_vnd: delta } = diff
  const minutes = diff.reasons.map((code) => /^DELAY_(\d+)M$/.exec(code)?.[1]).find(Boolean)
  return [
    ...(delta === null ? [] : [delta === 0 ? t('ask.costSame') : t(delta > 0 ? 'ask.costMore' : 'ask.costLess', { amount: moneyText(Math.abs(delta), locale) })]),
    ...(minutes ? [t('ask.delayed', { minutes })] : []),
  ]
}

/** The API does not know the plans of a change until the traveller confirms it, so they cannot be saved. */
export const isPreview = (response: Pick<M3ConciergeResponse, 'requires_edit_confirmation'>, outcome: 'applied' | 'cancelled' | undefined): boolean =>
  response.requires_edit_confirmation && outcome !== 'applied'

/** What became of a change that waited for a yes. `error` is an i18n key, `after` the last turn there was when it was applied. */
export type EditOutcome = { done?: 'applied' | 'cancelled'; error?: string; after?: string }

type CardTurn = { id: string; response?: Pick<M3ConciergeResponse, 'request_revision' | 'requires_edit_confirmation' | 'structured_request'> & { plan_previews: unknown[] } }

/** The turns whose cards still count: the change that waits for an answer, and the plans that can be saved. `older` have plans from before those. */
export function liveCards(turns: CardTurn[], edits: Record<string, EditOutcome>): { edit?: string; plans?: string; older: string[] } {
  const answered = turns.flatMap((turn, at) => turn.response ? [{ id: turn.id, at, response: turn.response }] : [])
  const change = answered.filter(({ response }) => response.requires_edit_confirmation).pop()
  // The API raises the revision when a waiting change is dropped or replaced.
  const waits = change && !edits[change.id]?.done && edits[change.id]?.error !== 'ask.sessionChanged' && answered[answered.length - 1].response.request_revision === change.response.request_revision
  const settled = answered
    .filter(({ id, response }) => response.plan_previews.length > 0 && !isPreview(response, edits[id]?.done))
    .map(({ id, at, response }) => ({ id, savable: Boolean(response.structured_request), at: edits[id]?.after ? turns.findIndex((turn) => turn.id === edits[id].after) + 0.5 : at }))
    .sort((a, b) => a.at - b.at)
  const newest = settled.map(({ savable }) => savable).lastIndexOf(true)
  return { edit: waits ? change.id : undefined, plans: settled[newest]?.id, older: settled.slice(0, Math.max(newest, 0)).map(({ id }) => id) }
}

/** The text for a failed request. The API's own text is in one language and may name codes. */
export function chatError(action: 'send' | 'edit' | 'save', reason: unknown): string {
  const { status = 0, code: name, response } = reason as { status?: number; code?: string; response?: { status?: number } }
  const code = response?.status ?? status
  if (code === 401) return 'ask.signedOut'
  if (action === 'save') return code === 409 || code === 422 ? 'ask.planOutdated' : code === 403 ? 'planner.notAllowed' : 'planner.saveFailed'
  // A conversation belongs to an account, so the API refuses it once the sign-in has ended.
  if (code === 403) return 'ask.signedOut'
  if (action === 'edit' && name === 'SLOT_UNAVAILABLE') return 'ask.sessionChanged'
  if (action === 'edit' && (code === 404 || code === 409)) return 'ask.editOutdated'
  return code === 429 ? 'ask.tooFast' : 'ask.failed'
}
