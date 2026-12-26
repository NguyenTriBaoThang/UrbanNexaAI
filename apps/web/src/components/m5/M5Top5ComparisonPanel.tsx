/** M5-18: up to five plans side by side, each stop with its price, trust label and reasons. */

import type { LocalText, M5PlanCandidate, M5Stop } from '../../api/m3m5'
import { useTranslation } from '../../i18n'
import { buildM4SelectionForPlan, emitM4SelectionEvent, formatUtilityPct } from '../trip/m5Helpers'
import { priceText, totalText, trustCounts, trustText } from '../trip/stopFacts'
import { noPlanReasons } from '../trip/tripRequest'

interface Props {
  plans: M5PlanCandidate[]
  groupSize: number
  notices?: LocalText[]
  /** The API's codes when no plan fits. */
  infeasibilityReasons?: string[]
  selectedPlanId?: string | null
  busy?: boolean
  onSelectPlan?: (plan: M5PlanCandidate) => void
  onSelectStop?: (plan: M5PlanCandidate, stop: M5Stop) => void
  /** Saves the trip and holds no seats. */
  onSavePlan?: (plan: M5PlanCandidate) => void
  saveLabel?: string
  /** The plan being saved, or with an error the one that could not be saved. */
  saveState?: { planId: string; error?: string } | null
  /** Holds the seats of the plan's sessions as well. */
  onHoldPlan?: (plan: M5PlanCandidate) => void
}

const PLAN_HUES = ['pink', 'teal', 'orange', 'green', 'plum']

export function M5Top5ComparisonPanel({
  plans, groupSize, notices = [], infeasibilityReasons = [], selectedPlanId, busy = false,
  onSelectPlan, onSelectStop, onSavePlan, saveLabel, saveState, onHoldPlan,
}: Props) {
  const { t, locale, formatDuration } = useTranslation()
  const en = locale === 'en'
  const tr = (vi: string, english: string) => (en ? english : vi)
  const formatTime = (iso: string) => {
    const d = new Date(iso)
    if (Number.isNaN(d.getTime())) return '—'
    return d.toLocaleTimeString(en ? 'en-GB' : 'vi-VN', {
      timeZone: 'Asia/Ho_Chi_Minh',
      hour: '2-digit',
      minute: '2-digit',
    })
  }
  const told = notices.length > 0 && <ul className="route-notices">{notices.map((notice) => <li key={notice.code}>{notice[locale]}</li>)}</ul>

  if (plans.length === 0) {
    return (
      <div role="status" className="empty-state-3d">
        <h3>{tr('Chưa có phương án khả thi', 'No plan fits yet')}</h3>
        {noPlanReasons(infeasibilityReasons, locale).map((reason) => <p key={reason}>{reason}</p>)}
        {told}
      </div>
    )
  }

  const booked = (plan: M5PlanCandidate) => plan.stops.filter((stop) => stop.stop_kind === 'BOOKED_SLOT').length
  return (
    <section aria-label={tr('So sánh các phương án', 'Plan comparison')} className="routes">
      <h3>{tr(`${plans.length} phương án để so sánh`, `${plans.length} ${plans.length === 1 ? 'plan' : 'plans'} to compare`)}</h3>
      <p className="routes-lead">
        {tr('Đây là phương án dự kiến, chưa giữ chỗ nào.', 'These are suggestions. No seats are held.')}
        {onSavePlan && plans.some(booked) && ` ${tr('Lưu lịch cũng không giữ chỗ: bạn đặt từng ca ở trang lịch trình.', 'Saving does not hold seats either: book each session from the trip page.')}`}
        {plans.length < 5 && ` ${tr('Chỉ tìm được ít hơn 5 phương án cho điều kiện này.', 'Fewer than five plans were found for these conditions.')}`}
      </p>
      {told}

      <div className="route-grid">
        {plans.map((plan, index) => {
          const selected = selectedPlanId === plan.plan_id
          const planName = <span className="sr-only">, {tr('phương án', 'plan')} {index + 1}</span>
          const saveError = saveState?.planId === plan.plan_id ? saveState.error : undefined
          const saving = saveState?.planId === plan.plan_id && !saveError
          const hasEstimatedRoute = !plan.route_verified || plan.legs.some((l) => l.is_estimated)
          return (
            <article key={plan.plan_id} data-hue={PLAN_HUES[index % PLAN_HUES.length]} className={`route-option ${selected ? 'is-selected' : ''}`}>
              <h3>{tr('Phương án', 'Plan')} {index + 1}</h3>
              <p className="route-sum">
                <strong>{totalText({ vnd: plan.total_cost_vnd, estimated: plan.cost_estimated, unknown: plan.unknown_price_count }, locale)}</strong>
              </p>
              <p>
                {tr('Hợp sở thích', 'Fits you')} {formatUtilityPct(plan.utility.fit_score)}, {tr('đi', 'travel')} {formatDuration(Math.round(plan.total_travel_sec / 60))}, {tr('chờ', 'wait')} {formatDuration(Math.round(plan.total_wait_sec / 60))}, {tr('về lúc', 'back at')} {formatTime(plan.estimated_return_at)}
              </p>
              <ol className="route-line">
                {plan.stops.map((stop) => (
                  <li key={stop.stop_id} className="is-stop">
                    <button
                      type="button"
                      onClick={() => {
                        emitM4SelectionEvent(buildM4SelectionForPlan(plan, stop))
                        onSelectStop?.(plan, stop)
                      }}
                    >
                      <time dateTime={stop.service_start_at}>{formatTime(stop.service_start_at)} {tr('đến', 'to')} {formatTime(stop.departure_at)}</time>
                      <strong>{stop.poi_name}</strong>
                    </button>
                    {stop.stop_kind === 'BOOKED_SLOT' && <span>{tr('Ca cần đặt chỗ', 'Session to book')}{stop.experience_name ? `: ${stop.experience_name}` : ''}</span>}
                    {(stop.is_must || stop.is_locked_slot) && <span>{tr('Điểm bạn chọn', 'Your pick')}</span>}
                    <span>{priceText(stop, groupSize, locale)}</span>
                    <span>{trustText(stop, locale)}</span>
                    {stop.taste_reasons.length > 0 && <span>{tr('Hợp vì', 'Why it fits')}: {stop.taste_reasons.map((reason) => reason[locale]).join('. ')}</span>}
                    {stop.taste_caution && <span className="is-warn">{tr('Lưu ý', 'Note')}: {stop.taste_caution[locale]}</span>}
                    {!stop.hours_known && <span className="is-warn">{t('itinerary.hoursUnknown')}</span>}
                    {stop.diet_note && <span>{en ? t('insight.dietNote') : stop.diet_note}</span>}
                  </li>
                ))}
              </ol>
              <div className="route-notes">
                {/* The server writes these two in Vietnamese only; the figures above say the same in both languages. */}
                {!en && plan.strengths.slice(0, 1).map((s) => <p key={s} className="is-good">{s}</p>)}
                {!en && plan.trade_offs.map((tradeOff) => <p key={tradeOff}>Đánh đổi: {tradeOff}</p>)}
                {hasEstimatedRoute && !notices.some((notice) => notice.code === 'TRAVEL_TIME_ESTIMATED') && <p>{tr('Thời gian đi là ước tính', 'Travel times are estimates')}</p>}
                <p className="is-quiet">{trustCounts(plan.stops, locale)}</p>
              </div>
              {/* The button being used is not disabled, or a keyboard user would lose their place. */}
              {onSavePlan && <button type="button" disabled={busy && !saving} aria-disabled={saving} onClick={() => { if (!saving) onSavePlan(plan) }} className="btn-plate">
                {saving ? t('planner.saving') : saveLabel}{planName}
              </button>}
              {saveError && <p role="alert" className="form-alert-3d">{saveError}</p>}
              {onHoldPlan && (
                <button type="button" disabled={busy} onClick={() => onHoldPlan(plan)} className="btn-plate">
                  {booked(plan) > 0
                    ? tr(`Giữ ${booked(plan)} ca trong 15 phút`, `Hold ${booked(plan)} slot(s) for 15 min`)
                    : tr('Lưu lịch trình', 'Save itinerary')}
                </button>
              )}
              <button
                type="button"
                disabled={busy}
                aria-pressed={selected}
                onClick={() => {
                  emitM4SelectionEvent(buildM4SelectionForPlan(plan))
                  onSelectPlan?.(plan)
                }}
                className="btn-line"
              >
                {tr('Xem trên bản đồ', 'Show on map')}{planName}
              </button>
            </article>
          )
        })}
      </div>
    </section>
  )
}
