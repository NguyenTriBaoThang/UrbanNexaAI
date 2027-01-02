import { lazy, Suspense, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { FolderOpen, Plus, X } from 'lucide-react'
import { useAuth } from '../auth'
import {
  ApiError, applyGroupReview, applyProposal, cancelGroupReview, getMessages, getTrip, listTrips, optionPlaces, reportDisruption,
  restoreVersion, setPin, streamGroupReview, tripLabel, type DisruptionReq, type GroupReview, type Place, type Proposal, type TripSummary,
} from '../api/trips'
import { saveTrip, streamTurn, type Action } from '../api/assistant'
import { Composer } from '../components/agent/Composer'
import { useVoice } from '../components/agent/useVoice'
import { voiceTurn } from '../components/trip/voiceTurn'
import { proposalVoice, replyVoice } from '../components/trip/voice'
import { Conversation } from '../components/assistant/Conversation'
import { OptionCards } from '../components/assistant/OptionCards'
import { StartScreen } from '../components/assistant/StartScreen'
import { TripPlan } from '../components/assistant/TripPlan'
import {
  apply, askToSave, changePlan, dayTitle, emptySession, keepSession, openedTrip, openSession, pick, pinLocally, pinned, savedChoice, shownVersion,
  startTurn, stopTurn, viewingOld, type Edits, type Option, type Session,
} from '../components/trip/assistant'
import { withTabStore } from '../components/trip/draftStore'
import GroupReviewPanel from '../components/trip/GroupReviewPanel'
import { type Selected } from '../components/trip/place'
import ProposalPanel from '../components/trip/ProposalPanel'
import TripPrintView from '../components/trip/TripPrintView'
import { buildTripPrintModel, type TripPrintModel } from '../components/trip/tripPrint'
import { useTheme } from '../theme'
import { useTranslation } from '../i18n'
import { useJourney } from '../journey'

// Itineraries made in the planner have their own API and are changed by chat on their own page.
const SavedItineraryChat = lazy(() => import('./ChatPage').then(({ ChatPage }) => ({ default: ChatPage })))
const TripMap = lazy(() => import('../components/trip/TripMap'))

const CENTER: [number, number] = [106.7009, 10.7769]
const NO_PLACES: Place[] = []
type Tab = 'talk' | 'plan' | 'map'

const wide = window.matchMedia('(min-width: 1100px)')
const useWide = () => useSyncExternalStore((changed) => { wide.addEventListener('change', changed); return () => wide.removeEventListener('change', changed) }, () => wide.matches)

/** The pressed button is gone after the view changes, so keyboard and screen reader users continue from here. */
const focusOn = (selector: string) => requestAnimationFrame(() => document.querySelector<HTMLElement>(selector)?.focus())

function Assistant({ owner }: { owner: string }) {
  const guest = owner === 'guest'
  const { locale } = useTranslation()
  const theme = useTheme() // the map is drawn in one of two styles
  const en = locale === 'en'
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const { syncChatTrip, syncChatItinerary } = useJourney()
  const [opened] = useState(() => withTabStore((store) => openSession(store, owner)) ?? { session: emptySession(), save: false })
  const [session, setSession] = useState<Session>(opened.session)
  // Streams and saves outlive the render that started them, so they read the newest session here.
  const live = useRef(session)
  const update = (change: (session: Session) => Session) => { live.current = change(live.current); setSession(live.current) }
  const [draft, setDraft] = useState(() => (params.get('ask') ?? params.get('prompt') ?? params.get('q') ?? '').trim().slice(0, 2000))
  const stream = useRef<AbortController | null>(null)
  const [streaming, setStreaming] = useState(false)
  const [acting, setActing] = useState(false)
  const [saving, setSaving] = useState<'idle' | 'saving' | 'failed'>('idle')
  const [notice, setNotice] = useState('')
  const [tab, setTab] = useState<Tab>('talk')
  const [shown, setShown] = useState('')
  const [selected, setSelected] = useState<Selected>(null)
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [review, setReview] = useState<GroupReview | null>(null)
  const [feedback, setFeedback] = useState('')
  const [trips, setTrips] = useState<TripSummary[]>([])
  const [printing, setPrinting] = useState<TripPrintModel | null>(null)
  const isWide = useWide()
  const mapOpened = useRef(false)
  const [viewing, setViewing] = useState(false)
  const cameFrom = useRef<{ tab: Tab; button: HTMLElement | null }>({ tab: 'talk', button: null })
  const feed = useRef<HTMLDivElement>(null)
  const busy = streaming || acting || saving === 'saving'

  useEffect(() => { withTabStore((store) => keepSession(store, owner, session)) }, [owner, session])
  const loadTrips = () => { if (!guest) listTrips().then(setTrips).catch(() => undefined) }
  useEffect(loadTrips, [guest])
  useEffect(() => () => stream.current?.abort(), [])
  useEffect(() => {
    // Not run at once: StrictMode mounts twice and would send twice.
    const timer = setTimeout(() => {
      if (opened.save) void save()
      else if (location.state?.send && draft) void send(draft)
    })
    return () => clearTimeout(timer)
  }, [])
  const turnCount = session.turns.length
  const lastTurn = session.turns[turnCount - 1]
  useEffect(() => { feed.current?.scrollTo({ top: feed.current.scrollHeight }) }, [turnCount, lastTurn?.steps.length, lastTurn?.offered, lastTurn?.text, lastTurn?.questions, lastTurn?.facts, lastTurn?.failure, tab])
  useEffect(() => {
    if (!printing) return
    const done = () => setPrinting(null)
    window.addEventListener('afterprint', done)
    window.print()
    return () => window.removeEventListener('afterprint', done)
  }, [printing])

  const clearSide = () => { setNotice(''); setProposal(null); setReview(null); setSelected(null) }

  /** One change outside the conversation. A refusal is told next to the itinerary it is about. */
  async function act<T>(work: () => Promise<T>): Promise<T | undefined> {
    setActing(true)
    setNotice('')
    try { return await work() } catch (error) {
      if (error instanceof Error && error.message === 'unauthorized') return undefined
      if (error instanceof ApiError && error.status === 409 && live.current.trip) {
        const id = live.current.trip.id
        await openTrip(id).catch(() => undefined)
        setNotice(en ? 'This trip changed somewhere else. The latest version is open now, please try again.' : 'Chuyến này vừa đổi ở nơi khác. Mình đã mở bản mới nhất, bạn thử lại nhé.')
      } else setNotice(!en && error instanceof ApiError ? error.message : en ? 'That could not be done. Please try again.' : 'Chưa làm được việc này. Bạn thử lại nhé.')
      return undefined
    } finally { setActing(false) }
  }

  async function save() {
    const { plan } = live.current
    if (!plan?.brief || plan.saved) return
    setSaving('saving')
    try {
      const done = await saveTrip(live.current, plan)
      update((current) => savedChoice(current, done))
      setSaving('idle')
      loadTrips()
    } catch { setSaving('failed') }
  }

  async function run(action: Action, said: string) {
    if (stream.current) return
    const { trip } = live.current
    if (trip && viewingOld(live.current)) {
      const latest = await act(() => getTrip(trip.id))
      if (!latest) return
      update((current) => shownVersion(current, latest))
    }
    clearSide()
    setTab('talk')
    const before = live.current
    const abort = stream.current = new AbortController()
    setStreaming(true)
    update((current) => startTurn(current, said))
    await streamTurn(before, action, locale, (event) => { if (!abort.signal.aborted) update((current) => apply(current, event)) }, abort.signal, guest)
    update((current) => stopTurn(current, abort.signal.aborted))
    stream.current = null
    setStreaming(false)
    if (live.current.view === 'options') setShown(live.current.options[0].id)
    if (!guest && !abort.signal.aborted && live.current.view === 'plan') await save()
  }

  const send = (text: string) => {
    const message = text.trim()
    if (!message || busy) return
    setDraft('')
    if (location.search || location.state) navigate('/chat', { replace: true })
    return run({ action: 'message', message }, message)
  }
  const edit = (facts: Edits) => run({ action: 'edit', facts }, en ? 'I corrected the details. Plan it again.' : 'Mình đã sửa thông tin, bạn lên lại lịch nhé.')
  const stayName = (id: number) => live.current.plan?.stays?.find((place) => place.id === id)?.name ?? ''
  const redoDay = (day: number) => run({ action: 'redo_day', day }, en ? `Change day ${day + 1}.` : `Đổi ngày ${day + 1} giúp mình.`)
  const changeStay = (stay: number | 'other' | 'none') => run({ action: 'stay', stay }, stay === 'none' ? (en ? 'I already have a place to stay.' : 'Mình có chỗ ở rồi.')
    : typeof stay === 'number' ? (en ? `Change the hotel to ${stayName(stay)}.` : `Đổi khách sạn sang ${stayName(stay)} giúp mình.`)
      : live.current.plan?.itinerary.stay_place_id == null ? (en ? 'Add a hotel.' : 'Thêm khách sạn giúp mình.') : (en ? 'Find another hotel.' : 'Đổi khách sạn khác giúp mình.'))
  const confirm = (yes: boolean) => {
    const { pending } = live.current
    if (yes && pending) return run({ action: 'replan', message: pending.message }, en ? 'Yes, plan it again.' : 'Ừ, lập lại lịch đi.')
    update((current) => ({ ...current, pending: null }))
  }
  const choose = async (option: Option) => {
    clearSide()
    update((current) => pick(current, option))
    focusOn('.plan-head h2')
    if (!guest) await save()
  }
  const signInToSave = () => {
    withTabStore(askToSave)
    navigate('/login?next=/chat', { state: { from: '/chat' } })
  }
  const newTrip = () => { voice.stop(); clearSide(); setSaving('idle'); setTab('talk'); setDraft(''); setFeedback(''); update(emptySession) }

  async function openTrip(id: number) {
    voice.stop()
    const [view, messages] = await Promise.all([getTrip(id), getMessages(id)])
    clearSide()
    setSaving('idle')
    update(() => openedTrip(view, messages))
    if (view.itinerary) setTab('plan')
  }
  const viewVersion = (version: number) => act(async () => {
    voice.stop()
    const view = await getTrip(live.current.trip!.id, version)
    clearSide()
    update((current) => shownVersion(current, view))
  })
  const restore = () => act(async () => {
    const { trip } = live.current
    const done = await restoreVersion(trip!.id, trip!.version)
    clearSide()
    update((current) => { const next = changePlan(current, done); return { ...next, trip: next.trip && { ...next.trip, pins: done.pinned_place_ids } } })
  })
  const pin = (placeId: number, on: boolean) => {
    const { trip, plan } = live.current
    if (!plan?.saved || !trip) return update((current) => pinLocally(current, placeId, on))
    return act(async () => {
      const { pinned_place_ids } = await setPin(trip.id, placeId, on)
      update((current) => ({ ...current, trip: current.trip && { ...current.trip, pins: pinned_place_ids } }))
    })
  }
  const disrupt = (disruption: DisruptionReq) => act(async () => {
    const { trip } = live.current
    const result = await reportDisruption(trip!.id, trip!.version, disruption)
    setProposal(result)
    return result
  })
  const swap = (day: number, stop: number) => {
    const { plan, trip } = live.current
    if (plan!.saved && trip) return disrupt({ kind: 'disliked', day_index: day, stop_index: stop })
    const { place_id, start_time } = plan!.itinerary.days[day].stops[stop]
    const name = plan!.places[place_id]?.name ?? ''
    const message = plan!.itinerary.days.length > 1
      ? (en ? `Swap ${name} at ${start_time} on day ${day + 1} for another place` : `Đổi ${name} lúc ${start_time} ngày ${day + 1} sang chỗ khác`)
      : (en ? `Swap ${name} at ${start_time} for another place` : `Đổi ${name} lúc ${start_time} sang chỗ khác`)
    return run({ action: 'message', message }, message)
  }
  const applyOption = (index: number) => act(async () => {
    const done = await applyProposal(live.current.trip!.id, proposal!.proposal_id, index)
    clearSide()
    update((current) => changePlan(current, { ...done, changed: proposal!.options?.[index]?.changed }))
    return true
  })
  const previewGroup = () => act(async () => {
    const { trip } = live.current
    setReview(null)
    await streamGroupReview(trip!.id, trip!.version, feedback.trim(), (event) => {
      if (event.type === 'group_review_preview') setReview(event.review)
      if (event.type === 'error') throw new ApiError(event.code === 'stale_base' ? 409 : event.status ?? 500, event.message)
    })
  })
  const applyGroup = () => act(async () => {
    const done = await applyGroupReview(live.current.trip!.id, review!.review_id)
    clearSide()
    setFeedback('')
    update((current) => changePlan(current, { ...done, changed: review!.changed }))
  })
  const cancelGroup = () => act(async () => { await cancelGroupReview(live.current.trip!.id, review!.review_id); setReview(null) })
  const openPlanner = () => act(async () => {
    const view = await getTrip(live.current.trip!.id)
    syncChatTrip(view.trip_id, view.trip, en ? 'Ho Chi Minh City' : 'TP. Hồ Chí Minh')
    syncChatItinerary(view.itinerary, view.places, view.hub)
    navigate('/planner')
  })
  const print = () => {
    const { plan, trip } = live.current
    const title = plan!.days.length === 1 ? plan!.days[0].title : en ? 'Trip in Saigon' : 'Chuyến đi Sài Gòn'
    setPrinting(buildTripPrintModel(title, plan!.saved ? trip?.version ?? null : null, plan!.itinerary, plan!.places, new Date().toISOString(), plan!.brief?.travelers))
  }

  const watch = (open: boolean) => {
    if (open) {
      cameFrom.current = { tab, button: document.activeElement as HTMLElement | null }
      setTab('map') // on a narrow screen the map is behind a tab
    } else {
      const { tab, button } = cameFrom.current
      setTab(tab)
      if (button?.isConnected) requestAnimationFrame(() => button.focus())
      else focusOn('.journey [data-watch]') // the map draws its buttons again
    }
    setViewing(open)
  }

  const { plan, view, options } = session
  const comparing = view === 'options' && options.length > 0
  const option = comparing ? options.find(({ id }) => id === shown) ?? options[0] : null
  const onMap = option ?? (view === 'plan' ? plan : null)
  const found = streaming ? NO_PLACES : lastTurn?.places ?? NO_PLACES
  const drafting = streaming && Boolean(lastTurn?.facts) && !lastTurn?.offered && view !== 'plan'
  const hasStage = comparing || drafting || (view === 'plan' && plan != null) || found.length > 0
  const hasPlan = comparing || drafting || (view === 'plan' && plan != null)
  const currentTab: Tab = tab === 'plan' && !hasPlan || tab === 'map' && !onMap && !found.length ? 'talk' : tab
  if (currentTab === 'map') mapOpened.current = true
  const proposed = useMemo(() => proposal?.options?.flatMap(optionPlaces), [proposal])
  const stopActs = (day: number, stop: number) => {
    const { place_id } = plan!.itinerary.days[day].stops[stop]
    const held = pinned(session, place_id)
    const locked = busy || viewingOld(session)
    return <>
      <button type="button" className="chip" aria-pressed={held} disabled={locked} onClick={() => void pin(place_id, !held)}>{held ? (en ? 'Unpin' : 'Bỏ ghim') : (en ? 'Keep this stop' : 'Ghim chặng này')}</button>
      <button type="button" className="chip" disabled={locked || held} onClick={() => { watch(false); setTab('plan'); void swap(day, stop) }}>{en ? 'Swap this place' : 'Đổi chỗ này'}</button>
    </>
  }
  const voice = useVoice({
    en, busy, draft, onDraft: setDraft, context: proposal,
    replay: proposal ? proposalVoice(proposal, en) : replyVoice(session, en),
    onSpoken: text => voiceTurn(text, {
      en, session, proposal, selected, current: () => live.current, send, confirm, choose,
      disrupt, apply: applyOption, dismiss: () => setProposal(null),
    }),
  })
  const composer = <Composer value={draft} voice={voice.controls} capture={voice.capture} onChange={setDraft} onSubmit={() => void send(draft)} onStop={() => { voice.stop(); stream.current?.abort() }} busy={streaming}
    disabled={acting || saving === 'saving'} autoFocus={isWide && streaming} label={en ? 'Message to the assistant' : 'Tin nhắn cho trợ lý'} submit={en ? 'Send' : 'Gửi'}
    placeholder={view === 'plan' && plan ? (en ? 'What should change?' : 'Bạn muốn đổi gì trong lịch này?') : (en ? 'Who is going, when, and what do you enjoy?' : 'Đi với ai, lúc nào, thích gì?')} />
  const myTrips = trips.length > 0 && <TripList trips={trips} current={session.trip?.id} busy={busy} onOpen={(id) => void act(() => openTrip(id))} />

  if (!session.turns.length && !plan) return <StartScreen composer={composer} notice={notice} trips={trips} busy={busy} name={(trip) => name(trip, locale)}
    onAsk={(text) => void send(text)} onOpen={(id) => void act(() => openTrip(id))} />

  return <>
    <div className="talk app-shell" data-tab={currentTab} data-stage={hasStage || undefined} data-plan={hasPlan || undefined}
      onKeyDown={(event) => { if (event.key === 'Escape' && selected) { document.querySelector<HTMLElement>('.plan-name[aria-expanded="true"]')?.focus(); setSelected(null) } }}>
      {hasStage && <nav className="talk-tabs" aria-label={en ? 'Views' : 'Khung xem'}>
        {([['talk', en ? 'Chat' : 'Trò chuyện'], ['plan', en ? 'Itinerary' : 'Lịch trình'], ['map', en ? 'Map' : 'Bản đồ']] as const).map(([id, label]) =>
          <button key={id} type="button" aria-pressed={currentTab === id} disabled={id === 'plan' && !hasPlan || id === 'map' && !onMap && !found.length} onClick={() => setTab(id)}>{label}</button>)}
        {voice.active && currentTab !== 'talk' && <button type="button" className="voice-tab-stop" onClick={voice.stop}>{voice.end}</button>}
      </nav>}
      <section className="talk-main" aria-label={en ? 'Conversation' : 'Trò chuyện'}>
        <h1 className="sr-only">{en ? 'Trip assistant' : 'Trợ lý lên lịch'}</h1>
        <div className="talk-bar">
          <button type="button" className="link-btn" disabled={busy} onClick={newTrip}><Plus size={17} aria-hidden="true" />{en ? 'New trip' : 'Chuyến mới'}</button>
          {myTrips}
        </div>
        <div className="talk-scroll" ref={feed}>
          <Conversation session={session} busy={streaming} guest={guest} onSend={(text) => void send(text)} onEdit={(facts) => void edit(facts)}
            onConfirm={(yes) => void confirm(yes)} onShow={() => setTab('plan')} />
        </div>
        {composer}
      </section>
      {hasPlan && <section className="talk-plan" aria-label={en ? 'Itinerary' : 'Lịch trình'} aria-busy={streaming}>
        {notice && <p className="ask-note is-bad plan-notice" role="alert"><span>{notice}</span><button type="button" aria-label={en ? 'Dismiss' : 'Ẩn thông báo'} onClick={() => setNotice('')}><X size={17} aria-hidden="true" /></button></p>}
        {drafting ? <Skeleton /> : comparing
          ? <OptionCards options={options} shown={option!.id} busy={busy} onPick={choose} onShow={(id) => { setShown(id); setSelected(null); if (!isWide) setTab('map') }} />
          : <TripPlan session={session} busy={busy} guest={guest} saving={saving} selected={selected} onSelect={setSelected}
            onSave={guest ? signInToSave : () => void save()} onBack={options.length > 1 && plan?.option ? () => { clearSide(); update((current) => ({ ...current, view: 'options' })); focusOn('.option h2') } : undefined}
            onView={(version) => void viewVersion(version)} onRestore={() => void restore()} onPin={(id, on) => void pin(id, on)} onSwap={(day, stop) => void swap(day, stop)}
            onDisrupt={(disruption) => void disrupt(disruption)} onRedoDay={(day) => void redoDay(day)} onStay={(stay) => void changeStay(stay)} onPrint={print} onPlanner={() => void openPlanner()} onMap={() => setTab('map')} onWatch={() => watch(true)}
            feedback={feedback} onFeedback={setFeedback} onGroup={() => void previewGroup()}>
            {proposal && <ProposalPanel proposal={proposal} itinerary={plan!.itinerary} busy={busy} onApply={(index) => void applyOption(index)} onClose={() => setProposal(null)} />}
            {review && <GroupReviewPanel review={review} busy={busy} onApply={() => void applyGroup()} onCancel={() => void cancelGroup()} />}
          </TripPlan>}
      </section>}
      {hasStage && <section className="talk-map" aria-label={en ? 'Map' : 'Bản đồ'}>
        {(isWide || mapOpened.current) && <Suspense fallback={<div className="map-wait" />}>
          <TripMap key={theme} center={CENTER} searchPins={proposed ?? found} itinerary={onMap?.itinerary ?? null} places={onMap?.places ?? {}}
            selected={selected} onSelect={setSelected} pins={session.trip?.pins ?? []}
            viewing={viewing} onView={watch} acts={!comparing && (plan?.saved || plan?.brief) ? stopActs : undefined} />
        </Suspense>}
      </section>}
    </div>
    {printing && <TripPrintView model={printing} />}
  </>
}

/** Trips are named by their first plan. Older ones only have a city and a date. */
function name(trip: TripSummary, locale: 'vi' | 'en'): string {
  const plans = trip.spec.brief?.plans
  const date = trip.spec.start_date?.split('-').slice(1).reverse().join('/')
  const title = plans?.length ? dayTitle(plans[0].title) : ''
  return plans?.length ? [plans.length > 1 ? `${trip.spec.days} ${locale === 'en' ? 'days' : 'ngày'}: ${title}` : title, date].filter(Boolean).join(', ') : tripLabel(trip, locale)
}

function TripList({ trips, current, busy, onOpen }: { trips: TripSummary[]; current?: number; busy: boolean; onOpen: (id: number) => void }) {
  const { locale } = useTranslation()
  const menu = useRef<HTMLDetailsElement>(null)
  const close = () => { if (menu.current) menu.current.open = false }
  return (
    <details ref={menu} className="talk-trips" onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) close() }}
      onKeyDown={(event) => { if (event.key === 'Escape') { close(); menu.current?.querySelector('summary')?.focus() } }}>
      <summary><FolderOpen size={17} aria-hidden="true" />{locale === 'en' ? 'My trips' : 'Chuyến của tôi'}</summary>
      <ul>{trips.map((trip) => <li key={trip.id}><button type="button" disabled={busy} aria-current={trip.id === current || undefined} onClick={() => { close(); onOpen(trip.id) }}>{name(trip, locale)}</button></li>)}</ul>
    </details>
  )
}

/** The shape of two itineraries, while they are being worked out. */
function Skeleton() {
  return <div className="options is-waiting" aria-hidden="true">{[0, 1].map((card) => <div key={card} className="option"><i /><i /><i /><i /><i /></div>)}</div>
}

export default function TripChatPage() {
  const { user, loading } = useAuth()
  const location = useLocation()
  const { t } = useTranslation()
  if (loading) return <p className="page-wrap">{t('common.authChecking')}</p>
  if (user && user.role !== 'traveler') return <section className="page-wrap">{t('tripChat.travelerOnly')}</section>
  if (user && location.state?.editItinerary) {
    return <Suspense fallback={<p className="page-wrap">{t('common.authChecking')}</p>}><SavedItineraryChat /></Suspense>
  }
  return <Assistant key={user?.id ?? 'guest'} owner={user?.id ?? 'guest'} />
}
