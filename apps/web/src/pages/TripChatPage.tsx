import { useAuth } from '../auth'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import {
  ApiError, applyGroupReview, applyProposal, cancelGroupReview, clarifyAfter, confirmAfter, getMessages, getTrip,
  listTrips, optionPlaces, reportDisruption, restoreVersion, searchLine, setPin, streamGroupReview, streamPlan,
  streamReplan, streamTrip, tripLabel, viewingOld,
  type AgentEvent, type Answers, type ChatTripSpec, type Clarify, type ConfirmReplan, type DisruptionReq, type GroupReview, type Itinerary,
  type ItineraryEvent, type Place, type Proposal, type TripSummary,
} from '../api/trips'
import ChatPanel, { type ChatItem, type GroupReviewRetry } from '../components/trip/ChatPanel'
import ClarifyCard from '../components/trip/ClarifyCard'
import ConfirmCard from '../components/trip/ConfirmCard'
import FloatingPanel from '../components/trip/FloatingPanel'
import GroupReviewPanel from '../components/trip/GroupReviewPanel'
import MapView from '../components/trip/TripMap'
import ProposalPanel from '../components/trip/ProposalPanel'
import Rail from '../components/trip/Rail'
import Timeline from '../components/trip/Timeline'
import TripPrintView from '../components/trip/TripPrintView'
import { NARROW, setPanel, type Panels } from '../components/trip/layout'
import { readAsk } from '../components/trip/chatFacts'
import { type Selected } from '../components/trip/place'
import { buildTripPrintModel, type TripPrintModel } from '../components/trip/tripPrint'
import { useJourney } from '../journey'
import { categoryHue } from '../categories'
import { LivingPhoto } from '../components/cinema/LivingPhoto'
import { useTranslation } from '../i18n'
import { M3ConciergeDrawer } from '../components/m3/M3ConciergeDrawer'
import { conciergeDraft } from '../components/trip/plannerTransfer'

// Saved planner itineraries and numbered Chat trips use separate APIs and identifiers.
const SavedItineraryChat = lazy(() => import('./ChatPage').then(({ ChatPage }) => ({ default: ChatPage })))

function TripWorkspace({ submitted }: { submitted: string }) {
  const { user, setUser } = useAuth()
  const { t, formatCurrency, locale } = useTranslation()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [initialPrompt, setInitialPrompt] = useState(() => searchParams.get('prompt') ?? searchParams.get('q') ?? '')
  const resumeLast = useRef(!initialPrompt && !submitted)
  const submittedOnce = useRef(false)
  const { syncChatTrip, syncChatItinerary } = useJourney()
  const [chat, setChat] = useState<ChatItem[]>([])
  const [busy, setBusy] = useState(false)
  const [center, setCenter] = useState<[number, number]>([106.7009, 10.7769])
  const [searchPins, setSearchPins] = useState<Place[]>([])
  const [itinerary, setItinerary] = useState<Itinerary | null>(null)
  const [places, setPlaces] = useState<Record<string, Place>>({})
  const [viewSpec, setViewSpec] = useState<ChatTripSpec | null>(null)
  const budget = viewSpec?.budget ?? null
  const [clarify, setClarify] = useState<Clarify | null>(null)
  const [confirm, setConfirm] = useState<ConfirmReplan | null>(null)  // đổi Trip chờ người dùng đồng ý lập lại
  const [tripId, setTripId] = useState<number | null>(null)  // Trip đang mở: tin nhắn sau thuộc Trip này
  const [version, setVersion] = useState<number | null>(null)  // version Itinerary đang xem, gửi kèm Disruption
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [groupReview, setGroupReview] = useState<GroupReview | null>(null)
  const [groupReviewStale, setGroupReviewStale] = useState(false)
  const [groupReviewRetry, setGroupReviewRetry] = useState<GroupReviewRetry | null>(null)
  const [changed, setChanged] = useState<[number, number][]>([])  // Stop vừa đổi, tô viền trên Timeline
  const [versions, setVersions] = useState<number[]>([])
  const [latest, setLatest] = useState<number | null>(null)  // bản mới nhất; `version` là bản đang xem
  const [pins, setPins] = useState<number[]>([])
  const [trips, setTrips] = useState<TripSummary[]>([])
  const [selected, setSelected] = useState<Selected>(null)
  const [narrow, setNarrow] = useState(() => matchMedia(NARROW).matches)
  const [panels, setPanels] = useState<Panels>(() => ({ chat: true, timeline: !matchMedia(NARROW).matches }))
  const [unread, setUnread] = useState(0)  // tin mới đến lúc Chat đang thu gọn (badge)
  const [printModel, setPrintModel] = useState<TripPrintModel | null>(null)
  const chatOpen = useRef(true)  // ref: `add` trong closure của stream cũ vẫn đọc được trạng thái mới
  chatOpen.current = panels.chat

  useEffect(() => {
    if (!printModel) return
    const clearPrintModel = () => setPrintModel(null)
    window.addEventListener('afterprint', clearPrintModel)
    window.print()
    return () => window.removeEventListener('afterprint', clearPrintModel)
  }, [printModel])

  useEffect(() => {
    const m = matchMedia(NARROW)
    const on = () => { setNarrow(m.matches); if (m.matches) setPanels((p) => (p.chat && p.timeline ? { ...p, chat: false } : p)) }
    m.addEventListener('change', on)
    return () => m.removeEventListener('change', on)
  }, [])

  useEffect(() => {  // mở app: tải danh sách + mở Trip gần nhất
    if (!user) return
    let active = true
    listTrips().then((ts) => {
      if (!active) return
      setTrips(ts)
      if (resumeLast.current && ts.length > 0) openTrip(ts[0].id)
    }).catch(() => { /* server chưa chạy → giữ empty state, lỗi sẽ hiện khi gửi tin */ })
    return () => { active = false }
  }, [user?.id])


  const add = (item: ChatItem) => {
    setChat((c) => [...c, item])
    if (!chatOpen.current) setUnread((u) => u + 1)
  }
  const openPanel = (side: keyof Panels, open: boolean) => {
    if (side === 'chat' && open) setUnread(0)
    setPanels((p) => setPanel(p, side, open, narrow))
  }

  function handle(e: AgentEvent) {
    setClarify((c) => clarifyAfter(c, e))
    setConfirm((c) => confirmAfter(c, e))
    switch (e.type) {
      case 'thinking': add({ role: 'ai', text: e.text }); break
      case 'trip':
        if (e.trip_id !== tripId) {
          setVersions([]); setPins([]); setLatest(null)
          setGroupReview(null); setGroupReviewStale(false); setGroupReviewRetry(null)
        }
        syncChatTrip(e.trip_id, e.trip)
        setTripId(e.trip_id); setVersion(null); setProposal(null)
        setCenter(e.center); setViewSpec(e.trip); setItinerary(null)
        break
      case 'tool_call':
        add({ role: 'tool', text: searchLine(e), hue: categoryHue(e.agent) })
        setSearchPins((p) => [...p, ...e.places.filter((x) => !p.some((y) => y.id === x.id))])
        break
      case 'itinerary':
        syncChatItinerary(e.itinerary, e.places)
        setPlaces(e.places); setItinerary(e.itinerary); setVersion(e.version); setChanged(e.changed ?? []); setSearchPins([])
        setSelected(null); openPanel('timeline', true)
        setLatest(e.version); setVersions((vs) => vs.includes(e.version) ? vs : [...vs, e.version])
        add({ role: 'ai', text: e.itinerary.summary })
        break
      case 'group_review_preview':
        setGroupReview(e.review); setGroupReviewStale(false); setGroupReviewRetry(null)
        break
      case 'answer': add({ role: 'ai', text: e.text }); break
      case 'confirm_replan': break // ConfirmCard already displays the question.
      case 'error': add({ role: 'error', text: e.message }); break
    }
  }

  async function run(stream: (onEvent: (e: AgentEvent) => void) => Promise<void>) {
    setBusy(true)
    setSearchPins([])
    try {
      await stream(handle)
    } catch (err) {
      if (err instanceof Error && err.message === 'unauthorized') { setUser(null) }
      else add({ role: 'error', text: t('common.serverOffline') })
    } finally {
      setBusy(false)
    }
  }

  async function call<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(true)
    try {
      return await fn()
    } catch (err) {
      if (err instanceof Error && err.message === 'unauthorized') { setUser(null) }
      else if (err instanceof Error && !(err instanceof TypeError)) add({ role: 'error', text: err.message })
      else add({ role: 'error', text: t('common.serverOffline') })
    } finally {
      setBusy(false)
    }
  }

  function showView(v: { trip: ChatTripSpec; itinerary: Itinerary | null; places: Record<string, Place>; version: number | null }) {
    setViewSpec(v.trip)
    setItinerary(v.itinerary); setPlaces(v.places); setVersion(v.version); setChanged([])
    setProposal(null); setSearchPins([]); setSelected(null)
    if (v.itinerary) openPanel('timeline', true)
  }

  function syncLatestTrip(t: Awaited<ReturnType<typeof getTrip>>) {
    syncChatTrip(t.trip_id, t.trip)
    syncChatItinerary(t.itinerary, t.places, t.hub)
    setCenter(t.center); setVersions(t.versions); setLatest(t.version); setPins(t.pinned_place_ids)
    showView(t)
  }

  async function refreshLatestTrip() {
    const id = tripId
    if (id == null) return
    setBusy(true)
    try {
      const t = await getTrip(id)
      if (id === tripId) syncLatestTrip(t)
    } catch (err) {
      if (err instanceof Error && err.message === 'unauthorized') { setUser(null) }
      else add({ role: 'error', text: err instanceof Error ? err.message : t('itinerary.fetchLatestFailed') })
    } finally {
      setBusy(false)
    }
  }

  async function openTrip(id: number, withChat = true) {
    const t = await call(() => getTrip(id))
    if (!t) return
    syncChatTrip(t.trip_id, t.trip)
    syncChatItinerary(t.itinerary, t.places, t.hub)
    if (id !== tripId) {
      setGroupReview(null); setGroupReviewStale(false); setGroupReviewRetry(null)
    }
    setTripId(id); setCenter(t.center); setClarify(null); setConfirm(null)
    setVersions(t.versions); setLatest(t.version); setPins(t.pinned_place_ids)
    showView(t)
    if (withChat) {
      const ms = await call(() => getMessages(id))
      setChat((ms ?? []).map(({ role, text, version }) => ({ role, text, version })))
    }
  }

  const viewVersion = async (v: number) => {
    const t = await call(() => getTrip(tripId!, v))
    if (t) { setCenter(t.center); showView(t) }
    return Boolean(t)
  }

  const restore = async () => {
    const ev = await call(() => restoreVersion(tripId!, version!))
    if (!ev) return
    setVersions((vs) => [...vs, ev.version]); setLatest(ev.version); setPins(ev.pinned_place_ids)
    syncChatTrip(tripId!, ev.trip)
    syncChatItinerary(ev.itinerary, ev.places)
    showView(ev)
    add({ role: 'ai', text: t('tripChat.revertedTo', { from: version ?? 1, to: ev.version }) })
  }

  const pin = async (placeId: number, pinned: boolean) => {
    const r = await call(() => setPin(tripId!, placeId, pinned))
    if (r) setPins(r.pinned_place_ids)
  }


  const disrupt = async (d: DisruptionReq) => {
    const p = await call(() => reportDisruption(tripId!, version!, d))
    if (!p) return
    setProposal(p)
    setSearchPins((p.options ?? []).flatMap(optionPlaces))
  }

  async function submitGroupReview(feedback: string, sourceVersion: number, isRetry = false): Promise<boolean> {
    if (tripId == null) return false
    if (!isRetry) {
      add({ role: 'user', text: feedback, version: sourceVersion })
      setGroupReviewRetry(null)
    }
    let previewCreated = false
    let becameStale = false
    await run((on) => streamGroupReview(tripId, sourceVersion, feedback, (event) => {
      if (event.type === 'group_review_preview') previewCreated = true
      if (event.type === 'error' && (event.code === 'stale_base' || event.status === 409)) {
        becameStale = true
        setGroupReview(null)
        setGroupReviewStale(false)
        setGroupReviewRetry({
          feedback, sourceVersion,
          message: t('tripChat.newerVersionWarning', { source: sourceVersion }),
        })
      }
      on(event)
    }))
    if (previewCreated) setGroupReviewRetry(null)
    if (becameStale) await refreshLatestTrip()
    return previewCreated
  }

  const onGroupReview = (feedback: string, sourceVersion: number) => submitGroupReview(feedback, sourceVersion)

  async function retryGroupReview(feedback: string, sourceVersion: number): Promise<boolean> {
    if (groupReview && groupReviewStale && tripId != null) {
      const cancelled = await call(() => cancelGroupReview(tripId, groupReview.review_id))
      if (!cancelled) return false
      setGroupReview(null); setGroupReviewStale(false)
    }
    return submitGroupReview(feedback, sourceVersion, true)
  }

  const applyGroup = async () => {
    if (!groupReview || tripId == null) return
    const review = groupReview
    const appliedTripId = tripId
    setBusy(true)
    try {
      const event = await applyGroupReview(appliedTripId, review.review_id)
      setGroupReview(null); setGroupReviewStale(false); setGroupReviewRetry(null)
      setPlaces(event.places); setItinerary(event.itinerary); setVersion(event.version); setLatest(event.version)
      setChanged(review.changed)
      setVersions((currentVersions) => currentVersions.includes(event.version)
        ? currentVersions : [...currentVersions, event.version])
      add({ role: 'ai', text: t('tripChat.appliedPreview', { version: event.version }), version: event.version })
      try {
        const refreshed = await getTrip(appliedTripId)
        if (appliedTripId === tripId) syncLatestTrip(refreshed)
      } catch (err) {
        if (err instanceof Error && err.message === 'unauthorized') { setUser(null) }
        else add({ role: 'error', text: err instanceof Error ? err.message : t('itinerary.fetchLatestFailed') })
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setGroupReviewStale(true)
        setGroupReviewRetry({
          feedback: review.feedback, sourceVersion: review.source_version,
          message: t('tripChat.previewConflictWarning', { base: review.base_version }),
        })
        await refreshLatestTrip()
      } else if (err instanceof Error && err.message === 'unauthorized') {
        setUser(null)
      } else if (err instanceof Error && !(err instanceof TypeError)) {
        add({ role: 'error', text: err.message })
      } else {
        add({ role: 'error', text: t('common.serverOffline') })
      }
    } finally {
      setBusy(false)
    }
  }

  const cancelGroup = async () => {
    if (!groupReview || tripId == null) return
    const reviewWasStale = groupReviewStale
    const result = await call(() => cancelGroupReview(tripId, groupReview.review_id))
    if (!result) return
    setGroupReview(null); setGroupReviewStale(false)
    if (!reviewWasStale) setGroupReviewRetry(null)
  }

  const apply = async (option: number) => {
    const ev: ItineraryEvent | undefined = await call(() => applyProposal(tripId!, proposal!.proposal_id, option))
    if (!ev) return
    setChanged(proposal!.options?.[option]?.changed ?? [])
    setProposal(null); setSearchPins([]); setSelected(null)
    setPlaces(ev.places); setItinerary(ev.itinerary); setVersion(ev.version)
    syncChatItinerary(ev.itinerary, ev.places)
    setLatest(ev.version); setVersions((vs) => [...vs, ev.version])
    add({ role: 'ai', text: t('tripChat.appliedOption', { version: ev.version }) })
  }

  const send = async (message: string) => {
    resumeLast.current = false
    if (initialPrompt) {
      setInitialPrompt('')
      navigate('/chat?mode=workspace', { replace: true })
    }
    if (viewingOld(version, latest) && !(await viewVersion(latest!))) return
    add({ role: 'user', text: message })
    await run((on) => streamTrip(message, tripId, on))
    listTrips().then(setTrips).catch(() => {})
  }
  // Only a message already submitted in Concierge may auto-send. A URL prompt remains a draft.
  useEffect(() => {
    if (!submitted || submittedOnce.current) return
    submittedOnce.current = true
    void send(submitted)
  }, [submitted])

  const newTrip = () => {
    setTripId(null); setVersion(null); setProposal(null); setChat([]); setClarify(null); setConfirm(null)
    setItinerary(null); setSearchPins([]); setViewSpec(null); setVersions([]); setLatest(null); setPins([]); setSelected(null)
    setGroupReview(null); setGroupReviewStale(false); setGroupReviewRetry(null)
  }
  const answer = (tripId: number, a: Answers) => run((on) => streamPlan(tripId, a, on))

  const activeTrip = trips.find((t) => t.id === tripId)
  const current = activeTrip && viewSpec ? { ...activeTrip, spec: viewSpec } : activeTrip
  async function openPlanner() {
    if (busy || tripId == null) return
    if (confirm || proposal || groupReview || viewingOld(version, latest)) {
      add({ role: 'error', text: locale === 'en'
        ? 'Resolve pending edits and open the latest version before switching to Planner.'
        : 'Hãy xử lý chỉnh sửa đang chờ và mở phiên bản mới nhất trước khi sang Planner.' })
      return
    }
    const view = await call(() => getTrip(tripId))
    if (!view) return
    if (view.version !== version || !view.itinerary) {
      add({ role: 'error', text: locale === 'en' ? 'Reload the latest itinerary first.' : 'Hãy tải lại lịch trình mới nhất.' })
      return
    }
    syncChatTrip(view.trip_id, view.trip, current?.destination_name)
    syncChatItinerary(view.itinerary, view.places, view.hub)
    navigate('/planner')
  }
  const exportPdf = () => {
    if (!current || !itinerary || version == null) return
    setPrintModel(buildTripPrintModel(current, version, itinerary, places, new Date().toISOString()))
  }
  const left = panels.chat ? 80 + 340 + 16 : 80
  const right = itinerary && panels.timeline ? 384 + 32 : 16
  return (
    <>
      <div className="trip-workspace app-shell bg-stone-200 font-sans text-[var(--text-main)]">
        <MapView travelMode={current?.spec.travel_mode ?? undefined} center={center} searchPins={searchPins} itinerary={itinerary} places={places}
          selected={selected} onSelect={setSelected} padding={{ left, right }} pins={pins}
          onPin={tripId != null && version != null && !proposal && !busy && !viewingOld(version, latest) ? pin : undefined} />
        <Rail busy={busy} trips={trips} currentId={tripId} onNewTrip={tripId != null ? newTrip : undefined}
          onOpenTrip={(id) => openTrip(id)} />
        <FloatingPanel side="left" title={current ? tripLabel(current, locale) : t('tripChat.newTrip')}
          switchTo={narrow && itinerary ? { label: t('tripChat.itineraryPanel'), open: panels.timeline, show: () => openPanel('timeline', true) } : undefined}
          subtitle={budget != null ? t('tripChat.budget', { amount: formatCurrency(budget) }) : t('tripChat.assistant')}
          open={panels.chat} onToggle={() => openPanel('chat', !panels.chat)}
          badge={panels.chat ? 0 : unread}>
          <ChatPanel key={tripId ?? `new-${initialPrompt}`} items={chat} busy={busy} onSend={send}
            initialDraft={tripId == null ? initialPrompt : ''}
            versions={versions} version={version} latest={latest} reviewPending={groupReview != null}
            onGroupReview={onGroupReview} onRetryGroupReview={retryGroupReview} retry={groupReviewRetry}>
            {groupReview && <GroupReviewPanel review={groupReview} stale={groupReviewStale} busy={busy}
              onApply={applyGroup} onCancel={cancelGroup} />}
            {clarify && <ClarifyCard questions={clarify.questions} busy={busy}
              onSubmit={(a) => answer(clarify.tripId, a)} />}
            {confirm && <ConfirmCard text={confirm.text} busy={busy}
              onYes={() => run((on) => streamReplan(confirm, on))}
              onNo={() => void send(locale === 'en' ? 'Keep original' : 'Giữ nguyên')} />}
          </ChatPanel>
        </FloatingPanel>
        {itinerary && (
          <FloatingPanel side="right" title={t('tripChat.itineraryPanel')} open={panels.timeline}
            switchTo={narrow ? { label: unread ? `Chat (${unread})` : 'Chat', open: panels.chat, show: () => openPanel('chat', true) } : undefined}
            onToggle={() => openPanel('timeline', !panels.timeline)}>
            <Timeline itinerary={itinerary} places={places} budget={budget} travelers={viewSpec?.travelers} busy={busy} changed={changed}
              onReplanUnderBudget={tripId != null && version != null && !proposal ? () => run((on) =>
                streamReplan({ tripId, changes: {}, message: t('tripChat.replanUnderBudget') }, on)) : undefined}
              onDisrupt={tripId != null && version != null ? disrupt : undefined}
              versions={versions} version={version} latest={latest} pins={pins}
              onView={viewVersion} onRestore={restore} onPin={tripId != null && version != null && !proposal ? pin : undefined}
              onExportPdf={current && version != null ? exportPdf : undefined}
              onOpenPlanner={() => void openPlanner()}
              selected={selected} onSelect={setSelected}>
              {proposal && <ProposalPanel proposal={proposal} itinerary={itinerary} busy={busy} onApply={apply}
                onClose={() => { setProposal(null); setSearchPins([]) }} />}
            </Timeline>
          </FloatingPanel>
        )}
      </div>
      {printModel && <TripPrintView model={printModel} />}
    </>
  )
}

export default function TripChatPage() {
  const { user, loading } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const { t, locale } = useTranslation()
  const [searchParams, setSearchParams] = useSearchParams()
  const { setTrip } = useJourney()
  // Kept in the address until there is somebody to show it to: the way back from the sign-in page needs it.
  const [ask] = useState(() => readAsk(searchParams))
  const askShown = user?.role === 'traveler' && searchParams.has('ask')
  useEffect(() => {
    if (askShown) setSearchParams((current) => { current.delete('ask'); return current }, { replace: true, state: location.state })
  }, [askShown])
  const [submitted, setSubmitted] = useState('')
  const [chatMode, setChatMode] = useState<'concierge' | 'workspace'>(() =>
    searchParams.get('mode') === 'workspace' || searchParams.has('prompt') || searchParams.has('q') ? 'workspace' : 'concierge',
  )
  if (loading) return <p className="page-wrap">{t('common.authChecking')}</p>
  if (!user) return <section className="night-window"><LivingPhoto src="/cinema/saigon-sm.webp" rain focus={[.55, .3]} /><h1>{t('tripChat.loginRequired')}</h1><p>{locale === 'en' ? 'Plans, group votes and bookings are kept in your account.' : 'Lịch trình, góp ý của nhóm và đặt chỗ được giữ trong tài khoản.'}</p><Link className="btn-mark" to="/login?next=/chat" state={{ from: location.pathname + location.search }}>{t('nav.login')}</Link></section>
  if (user.role !== 'traveler') return <section className="page-wrap">{t('tripChat.travelerOnly')}</section>
  if (location.state?.editItinerary) {
    return <Suspense fallback={<p className="page-wrap">{t('common.authChecking')}</p>}><SavedItineraryChat /></Suspense>
  }
  return (
    <div className="assistant">
      <div className="concierge-tabs">
        <button
          type="button"
          aria-pressed={chatMode === 'concierge'} onClick={() => { setSubmitted(''); setChatMode('concierge'); navigate('/chat', { replace: true }) }}
          className="chip"
        >
          {locale === 'en' ? 'Ask the assistant' : 'Hỏi trợ lý'}
        </button>
        <button
          type="button"
          aria-pressed={chatMode === 'workspace'} onClick={() => { setChatMode('workspace'); navigate('/chat?mode=workspace', { replace: true }) }}
          className="chip"
        >
          {locale === 'en' ? 'Multi-day trip' : 'Lịch trình nhiều ngày'}
        </button>
      </div>
      {chatMode === 'concierge' ? (
        <M3ConciergeDrawer onMultiDay={(message) => {
          setSubmitted(message)
          setChatMode('workspace')
          navigate('/chat?mode=workspace', { replace: true })
        }} initialInput={ask} onOpenItinerary={(id) => navigate(`/itinerary/${id}`)}
          onOpenPlanner={(...chat) => {
            setTrip(current => ({ ...current, ...conciergeDraft(...chat) }))
            navigate('/planner')
          }} />
      ) : (
        <TripWorkspace key={user.id} submitted={submitted} />
      )}
    </div>
  )
}
