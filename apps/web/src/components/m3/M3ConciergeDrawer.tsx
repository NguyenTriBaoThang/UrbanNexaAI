/** M3-23: Responsive Context-Aware AI Concierge UI with Evidence Cards, Top-5 Comparison, Diff Confirm & HITL Booking. */

import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, CalendarDays, Coffee, Route } from 'lucide-react'
import {
  confirmM3Booking,
  confirmM3Edit,
  sendM3ConciergeMessage,
  type M3ConciergeResponse,
  type M5PlanCandidate,
} from '../../api/m3m5'
import { buildIdempotencyKey, buildM4SelectionForPlan, emitM4SelectionEvent, formatDurationMin } from '../trip/m5Helpers'
import { AgentTrace } from '../agent/AgentTrace'
import { BriefText, Composer, Working } from '../agent/Composer'
import { MapAdapter, type MapPoint } from '../map/MapAdapter'
import { areaLabel, categoryHue } from '../../categories'
import { M5Top5ComparisonPanel } from '../m5/M5Top5ComparisonPanel'

interface Turn {
  id: string
  userText: string
  response?: M3ConciergeResponse
  error?: string
}

export function M3ConciergeDrawer({ locale = 'vi', onOpenItinerary, onOpenPlanner }: {
  locale?: 'vi' | 'en'
  onOpenItinerary?: (itineraryId: string) => void
  onOpenPlanner?: (request: NonNullable<M3ConciergeResponse['structured_request']>, visit?: import('../../types').ClassRequest | null) => void
}) {
  const en = locale === 'en'
  const [turns, setTurns] = useState<Turn[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [selectedPlanId, setSelectedPlanId] = useState<string | null>(null)
  const [selectedPlanVersion, setSelectedPlanVersion] = useState<number | null>(null)
  const [statusNotice, setStatusNotice] = useState<{ kind: 'success' | 'error'; text: string } | null>(null)
  const [resolvedEditRevisions, setResolvedEditRevisions] = useState<Record<string, 'applied' | 'cancelled'>>({})
  const last = turns[turns.length - 1]
  const awaitingConfirmation = last?.response?.requires_edit_confirmation && !resolvedEditRevisions[last.id]
  const currentPlan = !awaitingConfirmation && [...turns].reverse().find(turn =>
    turn.response?.structured_request && turn.response.plan_previews.length &&
    (!turn.response.requires_edit_confirmation || resolvedEditRevisions[turn.id] === 'applied'))
  const [mapPointId, setMapPointId] = useState<string>()
  const abortRef = useRef<AbortController | null>(null)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    return () => {
      abortRef.current?.abort()
    }
  }, [])

  // Bring the newest question to the top of the view, so its answer is read from the start.
  useEffect(() => {
    if (turns.length) endRef.current?.querySelector('article:last-of-type')?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }, [turns.length])

  // The map shows the plan being looked at, or else the latest places found.
  const answers = turns.flatMap(turn => turn.response &&
    (!turn.response.requires_edit_confirmation || resolvedEditRevisions[turn.id] === 'applied') ? [turn.response] : []).reverse()
  const shownPlan = answers.flatMap((answer) => answer.plan_previews).find((plan) => plan.plan_id === selectedPlanId)
  const latest = answers.find((answer) => answer.poi_cards.length > 0 || answer.plan_previews.length > 0)
  const mapPoints: MapPoint[] = shownPlan && latest?.plan_previews.length
    ? shownPlan.stops.map((stop, i) => ({ id: stop.stop_id, placeId: stop.poi_id, name: stop.poi_name, category: stop.category, latitude: stop.latitude, longitude: stop.longitude, number: i + 1 }))
    : (latest?.poi_cards ?? []).map((poi, i) => ({ id: poi.poi_id, placeId: poi.poi_id, name: poi.name, category: poi.category, latitude: poi.latitude, longitude: poi.longitude, number: i + 1, address: poi.address }))

  const quickPrompts = en
    ? [
        'Plan a 2-person trip tomorrow 09:00-15:00 budget 600k with coffee and culture',
        'Find verified cafes near Independence Palace',
        'Route from Saigon Central Post Office to Independence Palace by motorcycle',
      ]
    : [
        'Lập lịch 2 người ngày mai từ 9h đến 15h ngân sách 600k thích cafe và văn hóa',
        'Tìm quán cà phê và điểm văn hóa gần Dinh Độc Lập',
        'Chỉ đường từ Bưu điện Trung tâm Sài Gòn đến Dinh Độc Lập bằng xe máy',
      ]

  async function submitMessage(rawMessage: string) {
    const trimmed = rawMessage.trim()
    if (!trimmed || busy) return
    const turnId = `turn-${Date.now()}`
    setTurns((prev) => [...prev, { id: turnId, userText: trimmed }])
    setInput('')
    setBusy(true)
    setStatusNotice(null)

    const ctrl = new AbortController()
    abortRef.current = ctrl
    try {
      const res = await sendM3ConciergeMessage(
        {
          message: trimmed,
          conversation_id: conversationId,
          language: locale,
          selected_plan_id: selectedPlanId,
          selected_plan_version: selectedPlanVersion,
        },
        ctrl.signal,
      )
      setConversationId(res.conversation_id)
      // A new set of plans replaces the one on the map, unless the plan being viewed is still in it.
      if (!res.requires_edit_confirmation && res.plan_previews.length > 0 && !res.plan_previews.some((plan) => plan.plan_id === selectedPlanId)) {
        setSelectedPlanId(res.plan_previews[0].plan_id)
        setSelectedPlanVersion(res.plan_previews[0].version)
      }
      if (res.selection_event && !res.requires_edit_confirmation) {
        emitM4SelectionEvent({
          selectedPOIId: (res.selection_event.selectedPOIId as string | null) ?? null,
          selectedEntranceId: (res.selection_event.selectedEntranceId as string | null) ?? null,
          selectedPlanId: (res.selection_event.selectedPlanId as string | null) ?? null,
          planVersion: (res.selection_event.planVersion as number | null) ?? null,
          selectedLegId: (res.selection_event.selectedLegId as string | null) ?? null,
        })
      }
      setTurns((prev) => prev.map((t) => (t.id === turnId ? { ...t, response: res } : t)))
    } catch (err) {
      const msg = err instanceof Error && err.name === 'AbortError'
        ? (en ? 'Request cancelled.' : 'Đã hủy yêu cầu.')
        : err instanceof Error
          ? err.message
          : (en ? 'The assistant could not be reached. Try again.' : 'Chưa kết nối được trợ lý. Hãy thử lại.')
      setTurns((prev) => prev.map((t) => (t.id === turnId ? { ...t, error: msg } : t)))
    } finally {
      abortRef.current = null
      setBusy(false)
    }
  }

  function cancelActive() {
    abortRef.current?.abort()
  }

  async function handleConfirmEdit(turn: Turn, confirm: boolean) {
    if (!conversationId || busy) return
    setBusy(true)
    try {
      const res = await confirmM3Edit(conversationId, turn.response!.request_revision, confirm)
      const plan = turn.response?.plan_previews[0]
      if (res.applied && plan) {
        setSelectedPlanId(plan.plan_id)
        setSelectedPlanVersion(plan.version)
        emitM4SelectionEvent(buildM4SelectionForPlan(plan))
      }
      setResolvedEditRevisions((prev) => ({ ...prev, [turn.id]: res.applied ? 'applied' : 'cancelled' }))
      setStatusNotice({
        kind: 'success',
        text: res.applied
          ? (en ? 'The change is now in your itinerary.' : 'Đã cập nhật lịch trình.')
          : (en ? 'Change cancelled.' : 'Đã hủy thay đổi.'),
      })
    } catch (err) {
      setStatusNotice({
        kind: 'error',
        text: err instanceof Error
          ? err.message
          : (en ? 'Edit confirmation failed.' : 'Không thể xác nhận chỉnh sửa lịch trình.'),
      })
    } finally {
      setBusy(false)
    }
  }

  async function handleHoldFromChat(plan: M5PlanCandidate) {
    if (!conversationId || busy) return
    setBusy(true)
    try {
      const slotVersions: Record<string, number> = {}
      for (const s of plan.stops) {
        if (s.slot_id && s.slot_version != null) slotVersions[s.slot_id] = s.slot_version
      }
      const res = await confirmM3Booking(
        conversationId,
        plan.plan_id,
        buildIdempotencyKey('chat-hold', plan.plan_id),
        slotVersions,
      )
      setStatusNotice({
        kind: 'success',
        text: en
          ? `${res.holds.length} time slots held for 15 minutes.`
          : `Đã giữ ${res.holds.length} khung giờ trong 15 phút.`,
      })
      onOpenItinerary?.(res.itinerary_id)
    } catch (err) {
      setStatusNotice({
        kind: 'error',
        text: err instanceof Error
          ? err.message
          : (en ? 'Booking confirmation failed.' : 'Không thể xác nhận giữ chỗ.'),
      })
    } finally {
      setBusy(false)
    }
  }

  const reset = () => {
    abortRef.current?.abort()
    abortRef.current = null
    setBusy(false)
    setTurns([])
    setConversationId(null)
    setSelectedPlanId(null)
    setSelectedPlanVersion(null)
    setResolvedEditRevisions({})
    setStatusNotice(null)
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
        {turns.map((turn, index) => {
          const latest = index === turns.length - 1
          const active = turn === currentPlan
          const request = turn.response?.structured_request
          const visit = turn.response?.extracted_slots?.fixed_visit
          return (
          <article key={turn.id}>
            <p className="ask-me"><BriefText text={turn.userText} /></p>

            {turn.error && <p role="alert" className="ask-note is-bad">{turn.error}</p>}
            {!turn.error && !turn.response && <Working>{en ? 'Looking for a good answer…' : 'Đang tìm câu trả lời…'}</Working>}

            {turn.response && (
              <div className="ask-reply">
                <AgentTrace response={turn.response} en={en} />
                <p className="ask-text">{turn.response.reply}</p>
                {turn.response.security_flagged && <p className="ask-note is-bad">{en ? 'This request was blocked for safety.' : 'Yêu cầu này bị chặn vì lý do an toàn.'}</p>}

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
                      <li key={poi.poi_id} data-hue={categoryHue(poi.category)} onMouseEnter={() => setMapPointId(poi.poi_id)}>
                        <h3><Link to={`/places/${poi.poi_id}`}>{poi.name}{poi.branch_label ? ` (${poi.branch_label})` : ''}</Link></h3>
                        <p>{poi.address || areaLabel(poi.district)}</p>
                        <p>
                          <span>{poi.price_unknown || poi.price_vnd == null ? (en ? 'Price not known yet' : 'Chưa rõ giá') : poi.price_vnd === 0 ? (en ? 'Free' : 'Miễn phí') : `${poi.price_vnd.toLocaleString(en ? 'en-US' : 'vi-VN')} ₫`}</span>
                          <span>{poi.opening_hours || (en ? 'Opening hours not known yet' : 'Chưa rõ giờ mở cửa')}</span>
                        </p>
                        {poi.unknown_flags.includes('UNVERIFIED_SOURCE') && <p className="is-warn">{en ? 'Not verified yet, check before you go.' : 'Chưa xác minh, hãy kiểm tra trước khi đi.'}</p>}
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

                {request && turn.response.plan_previews.length > 0 && (
                  <div className="flex flex-wrap items-center justify-between gap-2 border-y border-[var(--border)] py-3 text-sm">
                    <div>
                      <strong>{request.group_size} {en ? 'travelers' : 'người'} · {request.budget_vnd.toLocaleString(en ? 'en-US' : 'vi-VN')} ₫</strong>
                      <div>{en ? 'Return by' : 'Về trước'} {new Date(request.end_at).toLocaleTimeString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit' })}
                        {visit && <> · {visit.name} {visit.start_time} ({en ? 'not booked' : 'chưa đặt chỗ'})</>}
                      </div>
                    </div>
                    {active && onOpenPlanner && (
                      <button type="button" className="btn-mark" disabled={busy}
                        onClick={() => onOpenPlanner(request, visit)}>
                        {en ? 'Open in Planner' : 'Mở trong Planner'}
                      </button>
                    )}
                  </div>
                )}

                {(latest || resolvedEditRevisions[turn.id]) && turn.response.requires_edit_confirmation && turn.response.edit_diff_preview && (
                  <div className="ask-card is-pending">
                    <h3>{en ? 'Apply this change?' : 'Áp dụng thay đổi này?'}</h3>
                    <p>
                      {en ? 'Cost difference' : 'Chênh lệch chi phí'}: {turn.response.edit_diff_preview.cost_delta_vnd.toLocaleString(en ? 'en-US' : 'vi-VN')} ₫
                    </p>
                    {resolvedEditRevisions[turn.id] ? (
                      <p><strong>{resolvedEditRevisions[turn.id] === 'applied'
                        ? (en ? 'Applied.' : 'Đã áp dụng.')
                        : (en ? 'Cancelled.' : 'Đã hủy.')}</strong></p>
                    ) : (
                      <div className="set-buttons">
                        <button type="button" disabled={busy} className="btn-mark" onClick={() => void handleConfirmEdit(turn, true)}>{en ? 'Apply' : 'Áp dụng'}</button>
                        <button type="button" disabled={busy} className="btn-line" onClick={() => void handleConfirmEdit(turn, false)}>{en ? 'Keep as is' : 'Giữ như cũ'}</button>
                      </div>
                    )}
                  </div>
                )}

                {turn.response.plan_previews.length > 0 && (
                  <M5Top5ComparisonPanel
                    plans={turn.response.plan_previews}
                    fewerThanFiveReason={turn.response.fewer_than_five_reason}
                    selectedPlanId={selectedPlanId}
                    busy={busy || !active}
                    locale={locale}
                    onSelectPlan={(p) => {
                      setSelectedPlanId(p.plan_id)
                      setSelectedPlanVersion(p.version)
                      emitM4SelectionEvent(buildM4SelectionForPlan(p))
                    }}
                    onHoldPlan={(p) => void handleHoldFromChat(p)}
                  />
                )}
              </div>
            )}
          </article>
          )
        })}

        {statusNotice && <p role={statusNotice.kind === 'error' ? 'alert' : 'status'} className={`ask-note ${statusNotice.kind === 'error' ? 'is-bad' : 'is-good'}`}>{statusNotice.text}</p>}
      </div>

      <Composer
        value={input}
        onChange={setInput}
        onSubmit={() => void submitMessage(input)}
        onStop={cancelActive}
        busy={busy}
        label={en ? 'Message the travel assistant' : 'Nhắn cho trợ lý du lịch'}
        placeholder={en ? 'Two days in Saigon, 2 people, 3 million VND, coffee and history' : 'Sài Gòn 2 ngày, 2 người, 3 triệu, thích cà phê và lịch sử'}
        submit={en ? 'Send' : 'Gửi'}
      />
      </div>
      {mapPoints.length > 0 && (
        <aside className="ask-map" aria-label={en ? 'Map' : 'Bản đồ'}>
          <MapAdapter points={mapPoints} selectedId={mapPointId} onSelect={setMapPointId} showJourneyTracker={false}
            mapFooterLabel={shownPlan ? (en ? 'Stops of the plan you are viewing' : 'Các điểm dừng của lịch trình đang xem') : (en ? 'Places the assistant found' : 'Địa điểm trợ lý vừa tìm')} />
        </aside>
      )}
    </section>
  )
}
