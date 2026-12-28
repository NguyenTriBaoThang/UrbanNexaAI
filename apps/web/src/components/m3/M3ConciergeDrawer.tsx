/** M3-23: Responsive Context-Aware AI Concierge UI with Evidence Cards, Top-5 Comparison & Diff Confirm. Saving holds no seats. */

import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, CalendarDays, Coffee, Route } from 'lucide-react'
import {
  confirmM3Edit,
  saveM5Plan,
  sendM3ConciergeMessage,
  type M3ConciergeResponse,
  type M5PlanCandidate,
  type StructuredTripRequest,
} from '../../api/m3m5'
import { getPOI } from '../../api/client'
import { conciergeDraft } from '../trip/plannerTransfer'
import { useTranslation } from '../../i18n'
import { ASK_LIMIT, chatError, editFacts, isMultiDayBrief, liveCards, understood, type EditOutcome } from '../trip/chatFacts'
import { cautionText, priceText, reasonsText, trustText } from '../trip/stopFacts'
import { tasteName } from '../planner/TastePicker'
import { buildM4SelectionForPlan, emitM4SelectionEvent, formatDurationMin } from '../trip/m5Helpers'
import { AgentTrace } from '../agent/AgentTrace'
import { BriefText, Composer, Working } from '../agent/Composer'
import { MapAdapter, type MapPoint } from '../map/MapAdapter'
import { areaLabel, categoryHue } from '../../categories'
import { M5Top5ComparisonPanel } from '../m5/M5Top5ComparisonPanel'

interface Turn {
  id: string
  userText: string
  response?: M3ConciergeResponse
  /** An i18n key. */
  error?: string
}

// The two buttons are gone once the change is settled, so a keyboard user continues from the result.
const focusWhenShown = (element: HTMLElement | null) => element?.focus({ preventScroll: true })

export function M3ConciergeDrawer({ onOpenItinerary, onOpenPlanner, onMultiDay, initialInput = '' }: {
  onOpenItinerary: (itineraryId: string) => void
  onMultiDay: (message: string) => void
  onOpenPlanner: (...chat: Parameters<typeof conciergeDraft>) => void
  /** A question to read and send, never sent by itself. */
  initialInput?: string
}) {
  const { t, locale } = useTranslation()
  const en = locale === 'en'
  const [turns, setTurns] = useState<Turn[]>([])
  const [input, setInput] = useState(initialInput)
  const [busy, setBusy] = useState(false)
  const [conversationId, setConversationId] = useState<string | null>(null)
  // The plan the API works on. A change that waits has plans the API does not know yet, so those are only viewed.
  const [openPlan, setOpenPlan] = useState<{ id: string; version: number } | null>(null)
  const [viewedPlanId, setViewedPlanId] = useState<string | null>(null)
  const [saveState, setSaveState] = useState<{ planId: string; error?: string } | null>(null)
  const saving = Boolean(saveState && !saveState.error)
  const [edits, setEdits] = useState<Record<string, EditOutcome>>({})
  const [pickedId, setPickedId] = useState<string>()
  const [hoveredId, setHoveredId] = useState<string>()
  const [fetchedNames, setFetchedNames] = useState<Record<string, string | null>>({})
  const abortRef = useRef<AbortController | null>(null)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    return () => {
      abortRef.current?.abort()
    }
  }, [])

  // Bring the newest question to the top of the view, so its answer is read from the start.
  useEffect(() => {
    const behavior = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'
    if (turns.length) endRef.current?.querySelector(':scope > article:last-of-type')?.scrollIntoView({ block: 'start', behavior })
  }, [turns.length])

  const live = liveCards(turns, edits)

  // The map shows the plan being looked at, or else the latest places found.
  const answers = turns.flatMap((turn) => turn.response ?? []).reverse()
  const shownPlan = answers.flatMap((answer) => answer.plan_previews).find((plan) => plan.plan_id === viewedPlanId)
  const latest = answers.find((answer) => answer.poi_cards.length > 0 || answer.plan_previews.length > 0)
  const mapPoints: MapPoint[] = shownPlan && latest?.plan_previews.length
    ? shownPlan.stops.map((stop, i) => ({ id: stop.stop_id, placeId: stop.poi_id, name: stop.poi_name, category: stop.category, latitude: stop.latitude, longitude: stop.longitude, number: i + 1 }))
    : (latest?.poi_cards ?? []).map((poi, i) => ({ id: poi.poi_id, placeId: poi.poi_id, name: poi.name, category: poi.category, latitude: poi.latitude, longitude: poi.longitude, number: i + 1, address: poi.address }))

  // A place left out is in no plan and on no card, so its name has to be looked up.
  const names = new Map(answers.flatMap((answer) => [
    ...answer.poi_cards.map((poi) => [poi.poi_id, poi.name] as const),
    ...answer.plan_previews.flatMap((plan) => plan.stops.map((stop) => [stop.poi_id, stop.poi_name] as const)),
  ]))
  const nameless = [...new Set(answers.flatMap(({ structured_request: request }) => request
    ? [...request.must_visit_poi_ids ?? [], ...request.prefer_poi_ids ?? [], ...request.excluded_poi_ids ?? []] : []))]
    .filter((id) => !names.has(id) && !(id in fetchedNames)).join('\n')
  useEffect(() => {
    if (!nameless) return
    for (const id of nameless.split('\n')) {
      void getPOI(id).then((place) => place.name, () => null).then((name) => setFetchedNames((current) => ({ ...current, [id]: name })))
    }
  }, [nameless])

  const namesOf = (response: M3ConciergeResponse) => ({
    places: Object.fromEntries([...Object.entries(fetchedNames).flatMap(([id, name]) => name ? [[id, name] as const] : []), ...names]),
    sessions: Object.fromEntries(response.plan_previews.flatMap((plan) => plan.stops.flatMap((stop) => stop.slot_id
      ? [[stop.slot_id, { name: stop.experience_name || stop.poi_name, start_at: stop.service_start_at }]] : []))),
  })

  const quickPrompts = en
    ? [
        'Plan a 2-person trip tomorrow 09:00-15:00 budget 600k with coffee and culture',
        'Find quiet cafes near Independence Palace',
        'Route from Saigon Central Post Office to Independence Palace by motorcycle',
      ]
    : [
        'Lập lịch 2 người ngày mai từ 9h đến 15h ngân sách 600k thích cafe và văn hóa',
        'Tìm quán cà phê và điểm văn hóa gần Dinh Độc Lập',
        'Chỉ đường từ Bưu điện Trung tâm Sài Gòn đến Dinh Độc Lập bằng xe máy',
      ]

  async function submitMessage(rawMessage: string) {
    const trimmed = rawMessage.trim()
    if (!trimmed || busy || saving) return
    if (isMultiDayBrief(trimmed)) {
      onMultiDay(trimmed)
      return
    }
    const turnId = `turn-${Date.now()}`
    setTurns((prev) => [...prev, { id: turnId, userText: trimmed }])
    setInput('')
    setBusy(true)
    setSaveState(null)
    setFetchedNames((current) => Object.fromEntries(Object.entries(current).filter(([, name]) => name))) // look again for those not found

    const ctrl = new AbortController()
    abortRef.current = ctrl
    try {
      const res = await sendM3ConciergeMessage(
        {
          message: trimmed,
          conversation_id: conversationId,
          language: locale,
          selected_poi_id: mapPoints.find((point) => point.id === pickedId)?.placeId,
          selected_plan_id: openPlan?.id,
          selected_plan_version: openPlan?.version,
        },
        ctrl.signal,
      )
      setConversationId(res.conversation_id)
      if (res.requires_edit_confirmation) setViewedPlanId(res.plan_previews[0]?.plan_id ?? null)
      // A new set of plans replaces the one on the map, unless the open plan is still in it.
      else if (res.plan_previews.length > 0) open(res.plan_previews.find((plan) => plan.plan_id === openPlan?.id) ?? res.plan_previews[0])
      if (res.selection_event && !res.requires_edit_confirmation) {
        emitM4SelectionEvent({
          selectedPOIId: (res.selection_event.selectedPOIId as string | null) ?? null,
          selectedEntranceId: (res.selection_event.selectedEntranceId as string | null) ?? null,
          selectedPlanId: (res.selection_event.selectedPlanId as string | null) ?? null,
          planVersion: (res.selection_event.planVersion as number | null) ?? null,
          selectedLegId: (res.selection_event.selectedLegId as string | null) ?? null,
        })
      }
      setTurns((prev) => prev.map((turn) => (turn.id === turnId ? { ...turn, response: res } : turn)))
    } catch (err) {
      const error = err instanceof Error && err.name === 'AbortError' ? 'ask.cancelled' : chatError('send', err)
      setTurns((prev) => prev.map((turn) => (turn.id === turnId ? { ...turn, error } : turn)))
    } finally {
      abortRef.current = null
      setBusy(false)
    }
  }

  function cancelActive() {
    abortRef.current?.abort()
  }

  function open(plan: M5PlanCandidate) {
    setOpenPlan({ id: plan.plan_id, version: plan.version })
    setViewedPlanId(plan.plan_id)
  }

  function view(turn: Turn, plan: M5PlanCandidate) {
    if (turn.id === live.plans) open(plan)
    else setViewedPlanId(plan.plan_id)
  }

  async function handleConfirmEdit(turnId: string, response: M3ConciergeResponse, confirm: boolean) {
    if (busy || saving) return
    setBusy(true)
    try {
      const { applied } = await confirmM3Edit(response.conversation_id, response.request_revision, confirm)
      setEdits((current) => ({ ...current, [turnId]: applied ? { done: 'applied', after: turns[turns.length - 1]?.id } : { done: 'cancelled' } }))
      if (!applied) setViewedPlanId(openPlan?.id ?? null)
      else if (response.plan_previews.length > 0) {
        const plan = response.plan_previews.find((item) => item.plan_id === viewedPlanId) ?? response.plan_previews[0]
        open(plan)
        emitM4SelectionEvent(buildM4SelectionForPlan(plan))
      }
    } catch (err) {
      setEdits((current) => ({ ...current, [turnId]: { error: chatError('edit', err) } }))
    } finally {
      setBusy(false)
    }
  }

  async function savePlan(plan: M5PlanCandidate, request: StructuredTripRequest) {
    if (busy || saving) return
    setSaveState({ planId: plan.plan_id })
    try {
      onOpenItinerary((await saveM5Plan(plan, request)).itinerary_id)
    } catch (err) {
      setSaveState({ planId: plan.plan_id, error: chatError('save', err) })
    }
  }

  const reset = () => {
    abortRef.current?.abort()
    abortRef.current = null
    setBusy(false)
    setTurns([])
    setConversationId(null)
    setOpenPlan(null)
    setViewedPlanId(null)
    setPickedId(undefined)
    setEdits({})
    setSaveState(null)
  }
  const modes: Record<string, string> = en
    ? { walking: 'walking', motorcycle: 'by motorbike', car: 'by car', driving: 'by car', transit: 'by public transport' }
    : { walking: 'đi bộ', motorcycle: 'xe máy', car: 'ô tô', driving: 'ô tô', transit: 'phương tiện công cộng' }

  return (
    <section className={`ask ${mapPoints.length ? 'has-map' : ''} ${turns.length ? '' : 'is-new'}`} aria-label={en ? 'Travel assistant' : 'Trợ lý du lịch'}>
      <div className="ask-main">
      {turns.length === 0 ? (
        <header className="ask-start">
          <h1>{en ? 'Where shall we go today?' : 'Hôm nay mình đi đâu?'}</h1>
          <p>{en
            ? 'Say how much time you have, what you enjoy and what you want to spend. You will get places, directions and up to five itineraries to compare.'
            : 'Bạn có bao nhiêu thời gian, thích gì, muốn chi bao nhiêu? Trợ lý sẽ tìm địa điểm, chỉ đường và đưa ra tối đa 5 lịch trình để bạn so sánh.'}</p>
          <ul>
            {quickPrompts.map((prompt, i) => {
              const [Icon, hue] = ([[CalendarDays, 'pink'], [Coffee, 'orange'], [Route, 'teal']] as const)[i]
              return <li key={prompt} data-hue={hue}><button type="button" onClick={() => void submitMessage(prompt)}><Icon size={26} strokeWidth={1.8} aria-hidden="true" /><span>{prompt}</span><ArrowRight size={18} aria-hidden="true" /></button></li>
            })}
          </ul>
        </header>
      ) : (
        <button type="button" onClick={reset} className="btn-line ask-new">{en ? 'New conversation' : 'Cuộc trò chuyện mới'}</button>
      )}

      <div className="ask-feed" aria-live="polite" ref={endRef}>
        {turns.map((turn) => {
          const request = turn.response?.structured_request
          const visit = turn.response?.extracted_slots?.fixed_visit
          return (
          <article key={turn.id}>
            <p className="ask-me"><BriefText text={turn.userText} /></p>

            {turn.error && <p role="alert" className="ask-note is-bad">{t(turn.error)}</p>}
            {!turn.error && !turn.response && <Working>{en ? 'Looking for a good answer…' : 'Đang tìm câu trả lời…'}</Working>}

            {turn.response && (
              <div className="ask-reply">
                <AgentTrace response={turn.response} en={en} />
                <p className="ask-text">{turn.response.reply}</p>
                {turn.response.security_flagged && <p className="ask-note is-bad">{en ? 'This request was blocked for safety.' : 'Yêu cầu này bị chặn vì lý do an toàn.'}</p>}

                {(turn.response.assumptions ?? []).map((assumed) => <p key={assumed.code} className="ask-assumed">{assumed[locale]}</p>)}
                {turn.response.clarification_chips.length > 0 && (
                  <div className="ask-chips" role="group" aria-label={en ? 'Quick answers' : 'Gợi ý trả lời nhanh'}>
                    {turn.response.clarification_chips.map((chip, idx) => (
                      <button key={`${chip.field}-${idx}`} type="button" disabled={busy} className="chip"
                        onClick={() => void submitMessage(typeof chip.value === 'string' ? chip.value : chip.label)}>{chip.label}</button>
                    ))}
                  </div>
                )}

                {turn.response.poi_cards.length > 0 && (
                  <ul className="ask-places">
                    {turn.response.poi_cards.map((poi) => (
                      <li key={poi.poi_id} data-hue={categoryHue(poi.category)} onMouseEnter={() => setHoveredId(poi.poi_id)} onMouseLeave={() => setHoveredId(undefined)}>
                        <h3><Link to={`/places/${poi.poi_id}`}>{poi.name}{poi.branch_label ? ` (${poi.branch_label})` : ''}</Link></h3>
                        <p>{poi.address || areaLabel(poi.district)}</p>
                        <p>
                          <span>{priceText({ ...poi, cost_vnd: poi.price_vnd ?? null }, 1, locale)}</span>
                          <span>{trustText(poi, locale)}</span>
                        </p>
                        {poi.opening_hours ? <p>{poi.opening_hours}</p> : <p className="is-warn">{t('itinerary.hoursUnknown')}</p>}
                        {(poi.taste_reasons?.length ?? 0) > 0 && <p>{reasonsText(poi.taste_reasons, locale)}</p>}
                        {poi.taste_caution && <p className="is-warn">{cautionText(poi.taste_caution, locale)}</p>}
                        {poi.diet_note && <p>{en ? t('insight.dietNote') : poi.diet_note}</p>}
                        {poi.source_url && <a href={poi.source_url} target="_blank" rel="noreferrer">{en ? 'Source' : 'Nguồn thông tin'}</a>}
                      </li>
                    ))}
                  </ul>
                )}

                {turn.response.route_card && (
                  <div className="ask-route">
                    <ol className="route-line">
                      <li><strong>{turn.response.route_card.origin_label}</strong></li>
                      <li><strong>{turn.response.route_card.destination_label}</strong></li>
                    </ol>
                    <p>
                      {turn.response.route_card.distance_m != null
                        ? <><b>{(turn.response.route_card.distance_m / 1000).toLocaleString(en ? 'en-US' : 'vi-VN', { maximumFractionDigits: 1 })} km</b>{turn.response.route_card.duration_sec != null && <b>{formatDurationMin(turn.response.route_card.duration_sec)}</b>}</>
                        : (en ? 'No route found yet' : 'Chưa tìm được đường đi')}
                      <span>{modes[turn.response.route_card.travel_mode] ?? turn.response.route_card.travel_mode}{turn.response.route_card.is_estimated ? (en ? ', estimated' : ', ước tính') : ''}</span>
                    </p>
                  </div>
                )}

                {turn.response.time_position_card && (
                  <div className="ask-card">
                    <h3>{turn.response.time_position_card.query_time}, {turn.response.time_position_card.label}</h3>
                    <p>{turn.response.time_position_card.uncertainty_note}</p>
                  </div>
                )}

                {turn.response.requires_edit_confirmation && turn.response.edit_diff_preview && (
                  <div className="ask-card is-pending">
                    <h3>{en ? 'Apply this change?' : 'Áp dụng thay đổi này?'}</h3>
                    {editFacts(turn.response.edit_diff_preview, locale, t).map((fact) => <p key={fact}>{fact}</p>)}
                    {edits[turn.id]?.done ? (
                      <p ref={focusWhenShown} tabIndex={-1}><strong>{edits[turn.id].done === 'applied'
                        ? (en ? 'Applied.' : 'Đã áp dụng.')
                        : (en ? 'Cancelled.' : 'Đã hủy.')}</strong></p>
                    ) : edits[turn.id]?.error === 'ask.sessionChanged' ? <p ref={focusWhenShown} tabIndex={-1} role="alert" className="ask-note is-bad">{t('ask.sessionChanged')}</p>
                      : live.edit !== turn.id ? <p>{t('ask.editOutdated')}</p> : (
                      <>
                        <p>{t('ask.previewPlans')}</p>
                        <div className="set-buttons">
                          <button type="button" aria-disabled={busy} className="btn-mark" onClick={() => void handleConfirmEdit(turn.id, turn.response!, true)}>{en ? 'Apply' : 'Áp dụng'}</button>
                          <button type="button" aria-disabled={busy} className="btn-line" onClick={() => void handleConfirmEdit(turn.id, turn.response!, false)}>{en ? 'Keep as is' : 'Giữ như cũ'}</button>
                        </div>
                        {edits[turn.id]?.error && <p role="alert" className="ask-note is-bad">{t(edits[turn.id].error!)}</p>}
                      </>
                    )}
                  </div>
                )}

                {request && (turn.response.plan_previews.length > 0 || turn.response.tools_invoked.includes('optimize_top5_plans')) && (
                  <div className="ask-understood">
                    <h3>{t('ask.understood')}</h3>
                    <dl>
                      {understood(request, {
                        locale, t, taste: (group, code) => tasteName(group, code, locale), place: (id) => names.get(id) ?? fetchedNames[id] ?? undefined,
                      }).map((fact) => <div key={fact.label}><dt>{fact.label}</dt><dd>{fact.value}</dd></div>)}
                      {visit && <div><dt>{t('ask.class')}</dt><dd>{visit.name} {visit.start_time} ({t('ask.notBooked')})</dd></div>}
                    </dl>
                    <p>{t('ask.correct')}</p>
                    {live.plans === turn.id && (
                      <button type="button" className="btn-line" disabled={busy || saving} onClick={() => onOpenPlanner(request, visit, namesOf(turn.response!))}>{t('ask.openPlanner')}</button>
                    )}
                  </div>
                )}

                {turn.response.plan_previews.length === 0 && (turn.response.notices?.length ?? 0) > 0 && (
                  <ul className="route-notices">{turn.response.notices?.map((notice) => <li key={notice.code}>{notice[locale]}</li>)}</ul>
                )}

                {live.older.includes(turn.id) && (
                  <p className="ask-note">{t('ask.olderPlans')}</p>
                )}
                {turn.response.plan_previews.length > 0 && (
                  <M5Top5ComparisonPanel
                    plans={turn.response.plan_previews}
                    groupSize={turn.response.structured_request?.group_size ?? 1}
                    notices={turn.response.notices}
                    selectedPlanId={viewedPlanId}
                    busy={busy || saving}
                    onSelectPlan={(plan) => view(turn, plan)}
                    onSelectStop={(plan, stop) => {
                      view(turn, plan)
                      setPickedId(stop.stop_id)
                    }}
                    onSavePlan={live.plans === turn.id
                      ? (plan) => void savePlan(plan, turn.response!.structured_request!) : undefined}
                    saveState={saveState?.error ? { ...saveState, error: t(saveState.error) } : saveState}
                  />
                )}
              </div>
            )}
          </article>
          )
        })}

      </div>

      <Composer
        value={input}
        onChange={setInput}
        onSubmit={() => void submitMessage(input)}
        onStop={cancelActive}
        busy={busy}
        disabled={saving}
        maxLength={ASK_LIMIT}
        label={en ? 'Message the travel assistant' : 'Nhắn cho trợ lý du lịch'}
        placeholder={en ? 'Two days in Saigon, 2 people, 3 million VND, coffee and history' : 'Sài Gòn 2 ngày, 2 người, 3 triệu, thích cà phê và lịch sử'}
        submit={en ? 'Send' : 'Gửi'}
      />
      </div>
      {mapPoints.length > 0 && (
        <aside className="ask-map" aria-label={en ? 'Map' : 'Bản đồ'}>
          <MapAdapter points={mapPoints} selectedId={hoveredId ?? pickedId} onSelect={setPickedId} showJourneyTracker={false}
            mapFooterLabel={shownPlan ? (en ? 'Stops of the plan you are viewing' : 'Các điểm dừng của lịch trình đang xem') : (en ? 'Places the assistant found' : 'Địa điểm trợ lý vừa tìm')} />
        </aside>
      )}
    </section>
  )
}
