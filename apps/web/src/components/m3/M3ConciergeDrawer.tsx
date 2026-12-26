/** M3-23: Responsive Context-Aware AI Concierge UI with Evidence Cards, Top-5 Comparison, Diff Confirm & HITL Booking. */

import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Check, Compass, ExternalLink, MapPin, Navigation, Send, ShieldAlert, Square, X } from 'lucide-react'
import {
  confirmM3Booking,
  confirmM3Edit,
  sendM3ConciergeMessage,
  type M3ConciergeResponse,
  type M5PlanCandidate,
} from '../../api/m3m5'
import { buildIdempotencyKey, buildM4SelectionForPlan, emitM4SelectionEvent, formatDurationMin } from '../trip/m5Helpers'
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
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => {
      abortRef.current?.abort()
    }
  }, [])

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
      if (res.plan_previews.length > 0 && !res.requires_edit_confirmation) {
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
          : (en ? 'Concierge request failed.' : 'Không thể kết nối AI Concierge.')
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
          ? (en ? `Applied edit (revision v${res.request_revision}).` : `Đã áp dụng chỉnh sửa (revision v${res.request_revision}).`)
          : (en ? 'Cancelled pending edit.' : 'Đã hủy bản chỉnh sửa nháp.'),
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
          ? `Held ${res.holds.length} slot(s) for 15 minutes (Itinerary ${res.itinerary_id}).`
          : `Đã xác nhận & giữ ${res.holds.length} ca trong 15 phút (Lịch trình ${res.itinerary_id}).`,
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

  return (
    <div className="city-concierge flex h-full min-h-[540px] flex-col rounded-2xl border border-[var(--border)] bg-[var(--bg-surface)]">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] px-4 py-3">
        <div className="flex items-center gap-2">
          <Compass className="h-5 w-5 text-emerald-700" aria-hidden="true" />
          <div>
            <h2 className="text-sm font-bold text-[var(--text-main)]">
              {en ? 'Your city concierge' : 'Trợ lý du lịch Sài Gòn'}
            </h2>
            <p className="text-[11px] text-[var(--text-muted)]">
              {conversationId ? `Session: ${conversationId}` : (en ? 'Verified places · Directions · Itineraries' : 'Địa điểm đã xác minh · Chỉ đường · Lịch trình')}
            </p>
          </div>
        </div>
        {turns.length > 0 && (
          <button
            type="button"
            onClick={() => {
              abortRef.current?.abort()
              abortRef.current = null
              setBusy(false)
              setTurns([])
              setConversationId(null)
              setSelectedPlanId(null)
              setSelectedPlanVersion(null)
              setResolvedEditRevisions({})
              setStatusNotice(null)
            }}
            className="rounded-lg border border-[var(--border)] px-2.5 py-1 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text-main)]"
          >
            {en ? 'New conversation' : 'Phiên mới'}
          </button>
        )}
      </header>

      <div className="flex-1 space-y-4 overflow-y-auto p-4" aria-live="polite">
        {turns.length === 0 && (
          <div className="city-greeting space-y-3 py-4">
            <h3>{en ? "Where shall we start?" : "Mình bắt đầu từ đâu?"}</h3>
            <p className="text-sm text-[var(--text-muted)]">
              {en
                ? 'Tell me how much time you have, what you enjoy and your budget. I can look up places, check routes and compare up to five plans.'
                : 'Bạn có bao nhiêu thời gian, thích đi đâu và muốn chi bao nhiêu? Mình có thể tìm địa điểm, kiểm tra đường đi và so sánh tối đa 5 lịch trình.'}
            </p>
            <div className="city-requests grid gap-2 sm:grid-cols-3">
              {quickPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => void submitMessage(prompt)}
                  className="rounded-xl border border-[var(--border)] p-3 text-left text-xs font-medium text-[var(--text-main)] hover:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-500"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((turn, index) => {
          const latest = index === turns.length - 1
          const active = turn === currentPlan
          const request = turn.response?.structured_request
          const visit = turn.response?.extracted_slots?.fixed_visit
          return (
          <div key={turn.id} className="space-y-3">
            <div className="ml-auto max-w-[85%] rounded-2xl bg-emerald-700 px-3.5 py-2.5 text-sm text-white">
              {turn.userText}
            </div>

            {turn.error && (
              <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-800">
                {turn.error}
              </div>
            )}

            {turn.response && (
              <div className="space-y-3 rounded-2xl border border-[var(--border)] bg-[var(--bg-muted,rgba(0,0,0,0.02))] p-3.5">
                <div className="flex flex-wrap items-center gap-2 text-[10px] font-semibold text-[var(--text-muted)]">
                  <span className="rounded bg-stone-200/70 px-1.5 py-0.5 dark:bg-stone-700">
                    rev {turn.response.request_revision}
                  </span>
                  <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-emerald-900">
                    {turn.response.intent.intents.join(' + ')}
                  </span>
                  <span>{turn.response.assistant_mode}</span>
                  <span>{Math.round(turn.response.latency_ms)} ms</span>
                  {turn.response.security_flagged && (
                    <span className="inline-flex items-center gap-1 rounded bg-red-100 px-1.5 py-0.5 text-red-800">
                      <ShieldAlert className="h-3 w-3" aria-hidden="true" /> Blocked
                    </span>
                  )}
                </div>

                <p className="whitespace-pre-line text-sm text-[var(--text-main)]">{turn.response.reply}</p>

                {/* Clarification Chips */}
                {turn.response.clarification_chips.length > 0 && (
                  <div className="flex flex-wrap gap-2" role="group" aria-label={en ? 'Quick answers' : 'Gợi ý trả lời nhanh'}>
                    {turn.response.clarification_chips.map((chip, idx) => (
                      <button
                        key={`${chip.field}-${idx}`}
                        type="button"
                        disabled={busy}
                        onClick={() => void submitMessage(typeof chip.value === 'string' ? chip.value : chip.label)}
                        className="rounded-full border border-emerald-300 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-900 hover:bg-emerald-100 focus:outline-none focus:ring-2 focus:ring-emerald-500"
                      >
                        {chip.label}
                      </button>
                    ))}
                  </div>
                )}

                {/* POI Evidence Cards (M3-15 & M3-17) */}
                {turn.response.poi_cards.length > 0 && (
                  <div className="grid gap-2 sm:grid-cols-2">
                    {turn.response.poi_cards.map((poi) => (
                      <div key={poi.poi_id} className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-3 text-xs">
                        <div className="flex items-start justify-between gap-2">
                          <strong className="text-[var(--text-main)]">
                            {poi.name}
                            {poi.branch_label ? ` (${poi.branch_label})` : ''}
                          </strong>
                          <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-800">
                            {poi.confidence}
                          </span>
                        </div>
                        <p className="mt-1 text-[11px] text-[var(--text-muted)]">{poi.address || poi.district}</p>
                        <div className="mt-1.5 flex flex-wrap gap-2 text-[11px]">
                          <span>{poi.price_unknown || poi.price_vnd == null ? (en ? 'Price unavailable' : 'Chưa rõ giá') : `${poi.price_vnd.toLocaleString('vi-VN')} ₫`}</span>
                          <span>• {poi.opening_hours || 'Giờ mở cửa chưa rõ'}</span>
                        </div>
                        {poi.unknown_flags.length > 0 && (
                          <p className="mt-1 inline-flex items-center gap-1 text-[10px] text-amber-800">
                            <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                            {poi.unknown_flags.join(', ')}
                          </p>
                        )}
                        <div className="mt-2 flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() =>
                              emitM4SelectionEvent({
                                selectedPOIId: poi.poi_id,
                                selectedEntranceId: poi.entrance_id ?? null,
                                selectedPlanId,
                                planVersion: selectedPlanVersion,
                                selectedLegId: null,
                              })
                            }
                            className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] px-2 py-1 text-[11px] font-semibold hover:border-emerald-600"
                          >
                            <MapPin className="h-3 w-3" aria-hidden="true" />
                            {en ? 'Focus on Map' : 'Chọn trên bản đồ'}
                          </button>
                          {poi.source_url && (
                            <a href={poi.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-[11px] text-emerald-700 underline">
                              {en ? 'Source' : 'Nguồn'} <ExternalLink className="h-3 w-3" />
                            </a>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {/* M2 Route Card (M3-18) */}
                {turn.response.route_card && (
                  <div className="rounded-xl border border-sky-200 bg-sky-50/70 p-3 text-xs text-sky-950">
                    <div className="flex items-center gap-1.5 font-semibold">
                      <Navigation className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>
                        {turn.response.route_card.origin_label} → {turn.response.route_card.destination_label} ({turn.response.route_card.travel_mode})
                      </span>
                    </div>
                    <p className="mt-1">
                      {turn.response.route_card.distance_m != null
                        ? `${(turn.response.route_card.distance_m / 1000).toFixed(2)} km · ${formatDurationMin(turn.response.route_card.duration_sec ?? 0)}`
                        : turn.response.route_card.status}
                      {turn.response.route_card.is_estimated ? (en ? ' (Estimated)' : ' (Ước tính)') : ''}
                    </p>
                  </div>
                )}

                {/* Time Position Card (M3-22) */}
                {turn.response.time_position_card && (
                  <div className="rounded-xl border border-indigo-200 bg-indigo-50/70 p-3 text-xs text-indigo-950">
                    <strong>{turn.response.time_position_card.query_time}</strong>: {turn.response.time_position_card.label}
                    <p className="mt-0.5 text-[10px] opacity-80">{turn.response.time_position_card.uncertainty_note}</p>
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
                      <button type="button" className="rounded-lg bg-emerald-700 px-3 py-2 text-white" disabled={busy}
                        onClick={() => onOpenPlanner(request, visit)}>
                        {en ? 'Open in Planner' : 'Mở trong Planner'}
                      </button>
                    )}
                  </div>
                )}

                {/* Safe Edit Preview Diff Confirmation (M3-21) */}
                {(latest || resolvedEditRevisions[turn.id]) && turn.response.requires_edit_confirmation && turn.response.edit_diff_preview && (
                  <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
                    <strong>{en ? 'Itinerary edit' : 'Thay đổi lịch trình'}</strong>
                    <p className="mt-1">
                      {en ? 'Cost delta' : 'Chênh lệch chi phí'}: {turn.response.edit_diff_preview.cost_delta_vnd.toLocaleString('vi-VN')} ₫
                    </p>
                    {resolvedEditRevisions[turn.id] ? (
                      <p className="mt-2 font-semibold text-emerald-800">
                        {resolvedEditRevisions[turn.id] === 'applied'
                          ? (en ? 'Edit applied.' : 'Đã áp dụng chỉnh sửa.')
                          : (en ? 'Pending edit cancelled.' : 'Đã hủy bản chỉnh sửa nháp.')}
                      </p>
                    ) : (
                      <div className="mt-2 flex gap-2">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleConfirmEdit(turn, true)}
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-3 py-1.5 font-semibold text-white"
                        >
                          <Check className="h-3.5 w-3.5" /> {en ? 'Apply edit' : 'Xác nhận áp dụng'}
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleConfirmEdit(turn, false)}
                          className="inline-flex items-center gap-1 rounded-lg border border-amber-400 px-3 py-1.5 font-semibold"
                        >
                          <X className="h-3.5 w-3.5" /> {en ? 'Cancel' : 'Hủy'}
                        </button>
                      </div>
                    )}
                  </div>
                )}

                {/* Inline M5 Top-5 Comparison (M3-19 & M3-20) */}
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
          </div>
          )
        })}

        {statusNotice && (
          <div
            role={statusNotice.kind === 'error' ? 'alert' : 'status'}
            className={
              statusNotice.kind === 'error'
                ? 'rounded-xl border border-red-300 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-900'
                : 'rounded-xl border border-emerald-300 bg-emerald-50 px-3.5 py-2.5 text-xs font-medium text-emerald-900'
            }
          >
            {statusNotice.text}
          </div>
        )}
      </div>

      <form
        className="flex items-center gap-2 border-t border-[var(--border)] p-3"
        onSubmit={(e) => {
          e.preventDefault()
          void submitMessage(input)
        }}
      >
        <input
          type="text"
          aria-label={en ? 'Ask UrbanNexaAI Concierge' : 'Nhập yêu cầu cho trợ lý AI M3'}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Escape' && busy) cancelActive()
          }}
          placeholder={
            en
              ? 'Ask for places, routes, Top 5 plans, timing, or edits...'
              : 'VD: Lập lịch 2 người mai 9h-15h ngân sách 500k, hoặc 12h tôi ở đâu?'
          }
          className="min-w-0 flex-1 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] px-3.5 py-2 text-sm text-[var(--text-main)] focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
        />
        {busy ? (
          <button
            type="button"
            onClick={cancelActive}
            aria-label={en ? 'Cancel request' : 'Hủy yêu cầu'}
            className="inline-flex items-center gap-1 rounded-xl bg-red-600 px-3.5 py-2 text-xs font-semibold text-white"
          >
            <Square className="h-3.5 w-3.5" aria-hidden="true" />
            {en ? 'Cancel' : 'Hủy'}
          </button>
        ) : (
          <button
            type="submit"
            disabled={!input.trim()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" aria-hidden="true" />
            {en ? 'Send' : 'Gửi'}
          </button>
        )}
      </form>
    </div>
  )
}
