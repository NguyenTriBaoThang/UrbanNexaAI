/** M5-18: Multi-Objective Top-5 Comparison Panel with Utility Breakdown, Trade-offs & M4 Sync. */

import type { M5PlanCandidate, M5Stop } from '../../api/m3m5'
import { buildM4SelectionForPlan, emitM4SelectionEvent, formatDurationMin, formatUtilityPct } from '../trip/m5Helpers'

interface Props {
  plans: M5PlanCandidate[]
  fewerThanFiveReason?: string | null
  selectedPlanId?: string | null
  busy?: boolean
  locale?: 'vi' | 'en'
  onSelectPlan?: (plan: M5PlanCandidate) => void
  onSelectStop?: (plan: M5PlanCandidate, stop: M5Stop) => void
  onHoldPlan?: (plan: M5PlanCandidate) => void
}

function confidenceText(level: M5PlanCandidate['confidence_level'], en: boolean) {
  if (level === 'high') return en ? 'High confidence' : 'Độ tin cậy cao'
  if (level === 'low') return en ? 'Needs verification' : 'Cần kiểm chứng thêm'
  return en ? 'Verified catalog' : 'Danh mục đã xác minh'
}

const PLAN_HUES = ['pink', 'teal', 'orange', 'green', 'plum']

export function M5Top5ComparisonPanel({
  plans,
  fewerThanFiveReason,
  selectedPlanId,
  busy = false,
  locale = 'vi',
  onSelectPlan,
  onSelectStop,
  onHoldPlan,
}: Props) {
  const en = locale === 'en'
  const formatTime = (iso: string) => {
    const d = new Date(iso)
    if (Number.isNaN(d.getTime())) return '—'
    return d.toLocaleTimeString(en ? 'en-GB' : 'vi-VN', {
      timeZone: 'Asia/Ho_Chi_Minh',
      hour: '2-digit',
      minute: '2-digit',
    })
  }

  if (plans.length === 0) {
    return (
      <div role="status" className="empty-state-3d">
        <h3>{en ? 'No feasible plan found' : 'Chưa có phương án khả thi'}</h3>
        <p>
          {fewerThanFiveReason ||
            (en
              ? 'Required places, booked slots and your budget are never relaxed. Try a wider time window or a larger budget.'
              : 'Điểm bắt buộc, ca đặt chỗ và ngân sách không bị tự ý nới. Hãy thử khung giờ rộng hơn hoặc tăng ngân sách.')}
        </p>
      </div>
    )
  }

  return (
    <section aria-label={en ? 'Plan comparison' : 'So sánh các phương án'} className="routes">
      <h3>{en ? `${plans.length} plans to compare` : `${plans.length} phương án để so sánh`}</h3>
      <p className="routes-lead">{plans[0].preview_disclaimer}</p>
      {plans.length < 5 && fewerThanFiveReason && <p role="status" className="routes-lead">{fewerThanFiveReason}</p>}

      <div className="route-grid">
        {plans.map((plan, index) => {
          const selected = selectedPlanId === plan.plan_id
          const bookedCount = plan.stops.filter((s) => s.stop_kind === 'BOOKED_SLOT').length
          const hasEstimatedRoute = !plan.route_verified || plan.legs.some((l) => l.is_estimated)
          return (
            <article key={plan.plan_id} data-hue={PLAN_HUES[index % PLAN_HUES.length]} className={`route-option ${selected ? 'is-selected' : ''}`}>
              <h3>{en ? `Fits you ${formatUtilityPct(plan.utility.fit_score)}` : `Hợp sở thích ${formatUtilityPct(plan.utility.fit_score)}`}</h3>
              <p className="route-sum">
                <strong>{plan.total_cost_vnd.toLocaleString('vi-VN')} ₫</strong> {en ? 'per group' : 'cả nhóm'}
                {plan.stops.some((s) => s.cost_unknown) && (en ? ', some prices unknown' : ', có điểm chưa rõ giá')}
              </p>
              <p>
                {en ? 'Travel' : 'Đi'} {formatDurationMin(plan.total_travel_sec)}, {en ? 'wait' : 'chờ'} {formatDurationMin(plan.total_wait_sec)}, {en ? 'back at' : 'về lúc'} {formatTime(plan.estimated_return_at)}
                {plan.buffer_min > 0 && (en ? ` with ${plan.buffer_min} min to spare` : `, dư ${plan.buffer_min} phút`)}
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
                      <time dateTime={stop.service_start_at}>{formatTime(stop.service_start_at)} {en ? 'to' : 'đến'} {formatTime(stop.departure_at)}</time>
                      <strong>{stop.poi_name}</strong>
                      {(stop.stop_kind === 'BOOKED_SLOT' || stop.is_must || stop.is_locked_slot) && (
                        <span>
                          {[
                            stop.stop_kind === 'BOOKED_SLOT' && (en ? 'Booked session' : 'Ca đặt chỗ'),
                            (stop.is_must || stop.is_locked_slot) && (en ? 'Required stop' : 'Điểm bắt buộc'),
                          ].filter(Boolean).join(', ')}
                        </span>
                      )}
                    </button>
                  </li>
                ))}
              </ol>
              <div className="route-notes">
                {plan.strengths.slice(0, 1).map((s) => <p key={s} className="is-good">{s}</p>)}
                {plan.trade_offs.map((tr) => <p key={tr}>{en ? 'Trade-off' : 'Đánh đổi'}: {tr}</p>)}
                {hasEstimatedRoute && <p>{en ? 'Travel time is estimated.' : 'Thời gian đi là ước tính.'}</p>}
                <p className="is-quiet">{confidenceText(plan.confidence_level, en)}</p>
              </div>
              {onHoldPlan && (
                <button type="button" disabled={busy} onClick={() => onHoldPlan(plan)} className="btn-plate">
                  {bookedCount > 0
                    ? (en ? `Hold ${bookedCount} slot(s) for 15 min` : `Giữ ${bookedCount} ca trong 15 phút`)
                    : (en ? 'Save itinerary' : 'Lưu lịch trình')}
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
                {en ? 'Show on map' : 'Xem trên bản đồ'}
              </button>
            </article>
          )
        })}
      </div>
    </section>
  )
}
