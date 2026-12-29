/** The assistant's conversation and the itinerary next to it. No React or DOM here, so the node test can load it. */
import type { Itinerary, Message, Place, TripView } from '../../api/trips'

export type Said = { vi: string; en: string }
export type Step = { id: string; status: 'running' | 'done' | 'failed'; label: Said; detail?: Said; ms?: number }
export type Fact = Said & { field: string; said: boolean }
/** Written by the API and sent back untouched. Only the fields the screen reads are named here. */
export type Brief = {
  travelers: number; companions: string; date: string; days: number; start: number | null; end: number | null
  budget_vnd: number | null; transport: string; vegetarian: boolean; plans: { title: string; idea: string; start: number }[]
  [field: string]: unknown
}
export type Edits = Partial<Pick<Brief, 'travelers' | 'companions' | 'date' | 'start' | 'end' | 'budget_vnd' | 'transport' | 'vegetarian'>>
export type Check = Said & { ok: boolean }
export type Option = {
  id: string; title: string; idea: string; days: { title: string; idea: string }[]; source: 'curated' | 'assistant'
  brief: Brief; missing: string[]; checks: Check[]; itinerary: Itinerary; places: Record<string, Place>
  /** Places to stay that fit the trip, the chosen one first. */
  stays?: Place[]
}
export type Question = { text: string; options: string[] }
export type Pending = { text: string; message: string; changes: Record<string, unknown> }
export type Failure = Said & { code: string }

/** A changed itinerary. `stays` and `brief` are only there when they changed too. */
export type Change = {
  itinerary: Itinerary; places: Record<string, Place>; changed?: [number, number][]; missing?: string[]; version?: number; trip_id?: number
  stays?: Place[]; brief?: Brief | null
}

export type AssistantEvent =
  | { type: 'run'; id: string }
  | ({ type: 'step' } & Step)
  | { type: 'understood'; text: string; facts: Fact[]; brief: Brief }
  | { type: 'options'; options: Option[]; notes: Said[]; vetted: boolean }
  | ({ type: 'itinerary' } & Change)
  | { type: 'answer'; text: string }
  | { type: 'places'; text: string; places: Place[] }
  | { type: 'ask'; questions: Question[] }
  | ({ type: 'confirm_replan' } & Pending)
  | ({ type: 'error' } & Failure)
  | { type: 'done' }

export type Turn = {
  id: number; user: string; steps: Step[]; run?: string; text?: string; facts?: Fact[]; notes?: Said[]
  places?: Place[]; questions?: Question[]; offered?: number; failure?: Failure; stopped?: boolean
}
/** The itinerary on screen. `saved` is false while it lives in this browser only. */
export type Plan = {
  brief: Brief | null; itinerary: Itinerary; places: Record<string, Place>; days: { title: string; idea: string }[]
  source?: Option['source']; option?: string; missing: string[]; checks: Check[]; changed: [number, number][]; saved: boolean; stays?: Place[]
}
export type Saved = { id: number; version: number; versions: number[]; latest: number; pins: number[] }
export type Session = {
  turns: Turn[]; heard: Brief | null; options: Option[]; view: 'talk' | 'options' | 'plan'
  plan: Plan | null; trip: Saved | null; pending: Pending | null
}

export const emptySession = (): Session => ({ turns: [], heard: null, options: [], view: 'talk', plan: null, trip: null, pending: null })

const KEPT_TURNS = 40
export const startTurn = (session: Session, user: string): Session => ({
  // A question waiting for a yes belongs to its own turn. The request that answers it was built before this.
  ...session, pending: null, turns: [...session.turns.slice(1 - KEPT_TURNS), { id: (session.turns[session.turns.length - 1]?.id ?? 0) + 1, user, steps: [] }],
})

const lastTurn = (session: Session, change: (turn: Turn) => Partial<Turn>): Session => ({
  ...session, turns: session.turns.map((turn, i) => i === session.turns.length - 1 ? { ...turn, ...change(turn) } : turn),
})

export const planOf = (option: Option): Plan => ({
  brief: option.brief, itinerary: option.itinerary, places: option.places, days: option.days, source: option.source, option: option.id,
  missing: option.missing, checks: option.checks, changed: [], saved: false, stays: option.stays,
})

export const pick = (session: Session, option: Option): Session => ({ ...session, view: 'plan', plan: planOf(option), heard: option.brief })

/** An API that rebuilds places from the catalog may leave out who vouches for them: keep what was already known. */
const withTrust = (next: Record<string, Place>, known: Record<string, Place> = {}): Record<string, Place> =>
  Object.fromEntries(Object.entries(next).map(([id, place]) => [id, { ...place, trust: place.trust ?? known[id]?.trust, area: place.area ?? known[id]?.area }]))

export function changePlan(session: Session, event: Change): Session {
  const { plan, trip } = session
  if (!plan) return session
  const version = event.version
  return {
    ...session, view: 'plan', heard: event.brief ?? session.heard,
    // The points checked against the request belong to the itinerary as it was built, so a change drops them.
    plan: { ...plan, itinerary: event.itinerary, places: withTrust(event.places, plan.places), changed: event.changed ?? [], missing: event.missing ?? [], checks: [], saved: version != null,
      brief: event.brief ?? plan.brief, // Dearer days may leave too little for the other rooms, so those are asked for again.
      stays: event.stays ?? (event.itinerary.total_cost > plan.itinerary.total_cost ? [] : plan.stays) },
    trip: trip && version != null ? { ...trip, version, latest: version, versions: [...new Set([...trip.versions, version])] } : trip,
  }
}

/** One event of the stream. The conversation shows it at once. */
export function apply(session: Session, event: AssistantEvent): Session {
  switch (event.type) {
    case 'run': return lastTurn(session, () => ({ run: event.id }))
    case 'step': {
      const { type: _, ...step } = event
      return lastTurn(session, ({ steps }) => ({
        steps: steps.some(({ id }) => id === step.id) ? steps.map((old) => old.id === step.id ? step : old) : [...steps, step],
      }))
    }
    case 'understood': return { ...lastTurn(session, () => ({ facts: event.facts })), heard: event.brief }
    case 'options': {
      const next = { ...lastTurn(session, () => ({ offered: event.options.length, notes: event.notes })), options: event.options, view: 'options' as const, pending: null }
      return event.options.length === 1 ? pick(next, event.options[0]) : next
    }
    case 'itinerary': return changePlan({ ...lastTurn(session, () => ({ text: event.itinerary.summary })), pending: null }, event)
    case 'answer': return { ...lastTurn(session, () => ({ text: event.text })), pending: null }
    case 'places': return lastTurn(session, () => ({ text: event.text, places: event.places }))
    case 'ask': return lastTurn(session, () => ({ questions: event.questions }))
    case 'confirm_replan': return { ...lastTurn(session, () => ({ text: event.text })), pending: { text: event.text, message: event.message, changes: event.changes } }
    case 'error': return lastTurn(session, () => ({ failure: { code: event.code, vi: event.vi, en: event.en } }))
    case 'done': return session
  }
}

export const failed = (session: Session, failure: Failure): Session => apply(session, { type: 'error', ...failure })
/** Steps left open by a closed connection or a pressed stop button will not finish. */
export const stopTurn = (session: Session, stopped = true): Session => lastTurn(session, ({ steps }) => ({
  stopped: stopped || undefined, steps: steps.map((step) => step.status === 'running' ? { ...step, status: 'failed' as const } : step),
}))

/** Trips saved earlier may carry "Ngày 1:" in the title of a day, and the screen numbers the days itself. */
export const dayTitle = (title: string) => title.replace(/^(?:ngày|day)\s+\d+\s*[:.\-–]\s*/i, '')

/** The plan of a saved version. Trips made before briefs existed have none, and can still be changed by message. */
const savedPlan = ({ trip, itinerary, places }: TripView): Plan | null => itinerary && ({
  brief: trip.brief ?? null, itinerary, places, days: trip.brief?.plans.map(({ title, idea }) => ({ title: dayTitle(title), idea })) ?? [],
  missing: [], checks: [], changed: [], saved: true,
})

/** A trip opened from the list: its messages become turns, and its latest version goes on screen. */
export function openedTrip(view: TripView, messages: Message[]): Session {
  const turns: Turn[] = []
  for (const { role, text } of messages) {
    const last = turns[turns.length - 1]
    if (role === 'ai' && last) last.text = last.text ? `${last.text}\n\n${text}` : text
    else turns.push({ id: turns.length + 1, user: role === 'user' ? text : '', steps: [], text: role === 'ai' ? text : undefined })
  }
  const plan = savedPlan(view)
  const version = view.version ?? 0
  return {
    ...emptySession(), turns: turns.slice(-KEPT_TURNS), heard: view.trip.brief ?? null, plan, view: plan ? 'plan' : 'talk',
    trip: { id: view.trip_id, version, versions: view.versions, latest: version, pins: view.pinned_place_ids },
  }
}

/** Another version of the trip that is open. */
export const shownVersion = (session: Session, view: TripView): Session => session.trip && view.version != null
  ? { ...session, plan: savedPlan(view), view: 'plan', trip: { ...session.trip, version: view.version } } : session

export const viewingOld = ({ trip, plan }: Session): boolean => Boolean(plan?.saved && trip && trip.version !== trip.latest)

/** The choice is now version `version` of a trip. What was checked against the request still holds. */
export function savedChoice(session: Session, done: { trip_id: number; version: number; pinned_place_ids: number[]; itinerary: Itinerary; places: Record<string, Place> }): Session {
  if (!session.plan) return session
  const before = session.trip?.id === done.trip_id ? session.trip.versions : []
  return {
    ...session, plan: { ...session.plan, itinerary: done.itinerary, places: done.places, saved: true },
    trip: { id: done.trip_id, version: done.version, latest: done.version, versions: [...new Set([...before, done.version])], pins: done.pinned_place_ids },
  }
}

/** Hours, legs and money are worked out again by the API, so only the choices travel. */
export const toDraft = ({ stay_place_id, days, summary }: Itinerary) => ({
  stay_place_id, summary, days: days.map((day) => ({
    stops: day.stops.map(({ place_id, start_time, duration_min, reason, pinned }) => ({ place_id, start_time, duration_min, reason, pinned })),
  })),
})

export const lines = (session: Session): { role: 'user' | 'ai'; text: string }[] => session.turns.flatMap((turn) => [
  ...(turn.user ? [{ role: 'user' as const, text: turn.user.slice(0, 2000) }] : []),
  ...(turn.text ? [{ role: 'ai' as const, text: turn.text.slice(0, 2000) }] : []),
]).slice(-60)

/** What a request carries: the saved trip by its number, or everything the API cannot know because it is only on screen. */
export function turnBody(session: Session) {
  const plan = session.view === 'plan' ? session.plan : null
  const pending = session.pending ?? undefined
  if (plan?.saved && session.trip) return { trip_id: session.trip.id, pending }
  return { conversation: lines(session), brief: (plan ? plan.brief : session.heard) ?? undefined, draft: plan?.brief ? toDraft(plan.itinerary) : undefined, pending }
}

export function pinned(session: Session, placeId: number): boolean {
  return session.trip && session.plan?.saved
    ? session.trip.pins.includes(placeId)
    : Boolean(session.plan?.itinerary.days.some((day) => day.stops.some((stop) => stop.place_id === placeId && stop.pinned)))
}

export function pinLocally(session: Session, placeId: number, on: boolean): Session {
  const { plan } = session
  if (!plan) return session
  const days = plan.itinerary.days.map((day) => ({ ...day, stops: day.stops.map((stop) => stop.place_id === placeId ? { ...stop, pinned: on } : stop) }))
  return { ...session, plan: { ...plan, itinerary: { ...plan.itinerary, days } } }
}

// Fact form

const clock = (minutes: number | null): string => minutes == null ? '' : `${String(Math.floor(minutes / 60) % 24).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
const minutes = (value: string): number | null => /^\d\d:\d\d$/.test(value) ? Number(value.slice(0, 2)) * 60 + Number(value.slice(3)) : null

export type FactForm = { date: string; start: string; end: string; travelers: string; companions: string; transport: string; budget: string; vegetarian: boolean }
export const factForm = (brief: Brief): FactForm => ({
  date: brief.date, start: clock(brief.start ?? brief.plans[0].start), end: clock(brief.end), travelers: String(brief.travelers), companions: brief.companions,
  transport: brief.transport, budget: brief.budget_vnd == null ? '' : String(brief.budget_vnd), vegetarian: brief.vegetarian,
})

/** Only what was changed. An end before the start is a night out that ends after midnight. */
export function factEdits(before: FactForm, after: FactForm): Edits {
  const start = minutes(after.start) ?? 0
  const end = minutes(after.end)
  const given: Record<keyof FactForm, Edits> = {
    date: { date: after.date }, start: { start }, end: { end: end == null ? null : end <= start ? end + 1440 : end },
    travelers: { travelers: Number(after.travelers) }, companions: { companions: after.companions }, transport: { transport: after.transport },
    budget: { budget_vnd: after.budget ? Number(after.budget) : null }, vegetarian: { vegetarian: after.vegetarian },
  }
  return Object.assign({}, ...(Object.keys(given) as (keyof FactForm)[]).filter((key) => before[key] !== after[key]).map((key) => given[key]))
}

// This browser tab

type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>
export const sessionKey = (owner: string) => `assistant:v1:${owner}`
const SAVE_AFTER_LOGIN = 'assistant:v1:save'

/** A guest who pressed save: the next account in this tab keeps the itinerary, once. */
export const askToSave = (store: Store) => store.setItem(SAVE_AFTER_LOGIN, '1')

function readSession(raw: string | null): Session | null {
  try {
    const saved = JSON.parse(raw ?? 'null') as Session | null
    return saved && Array.isArray(saved.turns) && Array.isArray(saved.options) ? stopTurn(saved, false) : null
  } catch { return null }
}

/** Reads only, because StrictMode asks twice. What a guest had on screen moves to the account they sign in to. */
export function openSession(store: Store, owner: string): { session: Session; save: boolean } {
  const guest = owner === 'guest' ? null : readSession(store.getItem(sessionKey('guest')))
  if (guest?.turns.length) return { session: guest, save: store.getItem(SAVE_AFTER_LOGIN) != null && guest.plan != null }
  return { session: readSession(store.getItem(sessionKey(owner))) ?? emptySession(), save: false }
}

export function keepSession(store: Store, owner: string, session: Session) {
  store.setItem(sessionKey(owner), JSON.stringify(session))
  if (owner === 'guest') return
  store.removeItem(sessionKey('guest'))
  store.removeItem(SAVE_AFTER_LOGIN)
}
