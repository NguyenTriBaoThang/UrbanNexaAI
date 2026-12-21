/** M5-18: Multi-Objective Top-5 Comparison Panel with Utility Breakdown, Trade-offs & M4 Sync. */

import { AlertTriangle, CheckCircle2, Clock3, Lock, MapPin, ShieldCheck, Sparkles, Wallet } from 'lucide-react'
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

function confidenceBadge(level: M5PlanCandidate['confidence_level'], en: boolean) {
  if (level === 'high') {
    return { text: en ? 'High confidence' : 'Độ tin cậy cao', cls: 'bg-emerald-100 text-emerald-800 border-emerald-200' }
  }
  if (level === 'low') {
    return { text: en ? 'Needs verification' : 'Cần kiểm chứng thêm', cls: 'bg-amber-100 text-amber-900 border-amber-300' }
  }
  return { text: en ? 'Verified catalog' : 'Catalog xác minh', cls: 'bg-sky-100 text-sky-900 border-sky-200' }
}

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
      <div role="status" className="rounded-2xl border border-[var(--border)] bg-[var(--bg-surface)] p-5 text-sm text-[var(--text-muted)]">
        <strong className="block text-[var(--text-main)]">
          {en ? 'No feasible multi-objective plans found.' : 'Chưa tìm thấy phương án khả thi thỏa toàn bộ ràng buộc cứng.'}
        </strong>
        <p className="mt-1">
          {fewerThanFiveReason ||
            (en
              ? 'Hard constraints (must-visit, slot capacity, budget, deadline + buffer) are never silently relaxed.'
              : 'Hệ thống không tự bỏ điểm bắt buộc hay nới ca đặt chỗ; hãy điều chỉnh khung giờ hoặc ngân sách.')}
        </p>
      </div>
    )
  }

  return (
    <section aria-label={en ? 'Top 5 multi-objective itinerary comparison' : 'So sánh Top 5 lịch trình đa mục tiêu'} className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            {en ? 'M5 Multi-Objective Pareto + MMR Top 5' : 'M5 Tối ưu đa mục tiêu · Pareto + MMR'}
          </span>
          <h3 className="mt-1 text-lg font-bold text-[var(--text-main)]">
            {en ? `${plans.length} distinct feasible options` : `${plans.length} phương án khả thi & đa dạng`}
          </h3>
        </div>
        <p className="max-w-md text-xs text-[var(--text-muted)]">
          {plans[0].preview_disclaimer}
        </p>
      </div>

      {plans.length < 5 && fewerThanFiveReason && (
        <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900">
          {fewerThanFiveReason}
        </p>
      )}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {plans.map((plan) => {
          const isSelected = selectedPlanId === plan.plan_id
          const badge = confidenceBadge(plan.confidence_level, en)
          const bookedCount = plan.stops.filter((s) => s.stop_kind === 'BOOKED_SLOT').length
          const hasUnknownCost = plan.stops.some((s) => s.cost_unknown)
          const hasEstimatedRoute = !plan.route_verified || plan.legs.some((l) => l.is_estimated)
          return (
            <article
              key={plan.plan_id}
              className={`flex flex-col rounded-2xl border p-4 transition-shadow ${
                isSelected
                  ? 'border-emerald-600 bg-[var(--bg-surface)] shadow-md ring-2 ring-emerald-500/20'
                  : 'border-[var(--border)] bg-[var(--bg-surface)] hover:shadow-sm'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="rounded-md bg-emerald-700 px-2 py-0.5 text-xs font-bold text-white">
                      #{plan.rank}
                    </span>
                    <span className="text-xs font-semibold text-[var(--text-main)]">
                      U = {plan.utility.total_utility.toFixed(4)}
                    </span>
                    {plan.pareto_nondominated && (
                      <span className="rounded-full border border-teal-200 bg-teal-50 px-2 py-0.5 text-[10px] font-semibold text-teal-800">
                        Pareto
                      </span>
                    )}
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1">
                    <span className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-semibold ${badge.cls}`}>
                      {badge.text}
                    </span>
                    {hasUnknownCost && (
                      <span className="inline-flex items-center gap-0.5 rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-900">
                        <AlertTriangle className="h-2.5 w-2.5" aria-hidden="true" />
                        {en ? 'Unknown price' : 'Chưa rõ giá'}
                      </span>
                    )}
                    {hasEstimatedRoute && (
                      <span className="inline-flex items-center gap-0.5 rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-900">
                        <AlertTriangle className="h-2.5 w-2.5" aria-hidden="true" />
                        {en ? 'Estimated travel' : 'Di chuyển ước tính'}
                      </span>
                    )}
                  </div>
                </div>
                <span className="text-[11px] text-[var(--text-muted)]">v{plan.version}</span>
              </div>

              {/* Key quantitative metrics */}
              <div className="mt-3 grid grid-cols-3 gap-2 rounded-xl bg-[var(--bg-muted,rgba(0,0,0,0.03))] p-2.5 text-xs">
                <div className="flex flex-col">
                  <span className="flex items-center gap-1 text-[10px] text-[var(--text-muted)]">
                    <Wallet className="h-3 w-3" aria-hidden="true" />
                    {en ? 'Group cost' : 'Nhóm'}
                  </span>
                  <strong className="text-[var(--text-main)]">{plan.total_cost_vnd.toLocaleString('vi-VN')} ₫</strong>
                </div>
                <div className="flex flex-col">
                  <span className="flex items-center gap-1 text-[10px] text-[var(--text-muted)]">
                    <Clock3 className="h-3 w-3" aria-hidden="true" />
                    {en ? 'Travel / Wait' : 'Đi / Chờ'}
                  </span>
                  <strong className="text-[var(--text-main)]">
                    {formatDurationMin(plan.total_travel_sec)} / {formatDurationMin(plan.total_wait_sec)}
                  </strong>
                </div>
                <div className="flex flex-col">
                  <span className="text-[10px] text-[var(--text-muted)]">{en ? 'Return' : 'Giờ về'}</span>
                  <strong className="text-[var(--text-main)]">
                    {formatTime(plan.estimated_return_at)}
                    {plan.buffer_min > 0 ? ` (+${plan.buffer_min}p)` : ''}
                  </strong>
                </div>
              </div>

              {/* Utility Breakdown Bars */}
              <div className="mt-3 space-y-1.5 text-[11px]">
                <div className="flex items-center justify-between">
                  <span className="text-[var(--text-muted)]">{en ? 'Interest Fit F(P)' : 'Độ phù hợp F(P)'}</span>
                  <span className="font-semibold text-[var(--text-main)]">{formatUtilityPct(plan.utility.fit_score)}</span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-stone-200 dark:bg-stone-700">
                  <div className="h-full rounded-full bg-emerald-600" style={{ width: formatUtilityPct(plan.utility.fit_score) }} />
                </div>
                <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-[10px] text-[var(--text-muted)]">
                  <span>{en ? 'Travel eff' : 'Tối ưu đi'}: {formatUtilityPct(plan.utility.travel_efficiency)}</span>
                  {plan.utility.budget_efficiency != null && (
                    <span>{en ? 'Budget eff' : 'Tối ưu giá'}: {formatUtilityPct(plan.utility.budget_efficiency)}</span>
                  )}
                  <span>{en ? 'Wait eff' : 'Ít chờ'}: {formatUtilityPct(plan.utility.wait_efficiency)}</span>
                </div>
              </div>

              {/* Timeline stops (clickable -> M4 selection sync) */}
              <ol className="mt-3 flex-1 space-y-2 border-l-2 border-emerald-200 pl-3">
                {plan.stops.map((stop) => (
                  <li key={stop.stop_id} className="text-xs">
                    <button
                      type="button"
                      onClick={() => {
                        emitM4SelectionEvent(buildM4SelectionForPlan(plan, stop))
                        onSelectStop?.(plan, stop)
                      }}
                      className="group w-full rounded-md text-left hover:text-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-500"
                    >
                      <div className="flex items-center gap-1 text-[10px] text-[var(--text-muted)]">
                        <span>{formatTime(stop.service_start_at)}–{formatTime(stop.departure_at)}</span>
                        {stop.stop_kind === 'BOOKED_SLOT' && (
                          <span className="rounded bg-amber-100 px-1 font-semibold text-amber-900">BOOKED_SLOT</span>
                        )}
                        {(stop.is_must || stop.is_locked_slot) && (
                          <span className="inline-flex items-center gap-0.5 rounded bg-emerald-100 px-1 font-semibold text-emerald-900">
                            <Lock className="h-2.5 w-2.5" aria-hidden="true" /> Must
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-1 font-semibold text-[var(--text-main)] group-hover:text-emerald-700">
                        <MapPin className="h-3 w-3 shrink-0" aria-hidden="true" />
                        <span className="truncate">{stop.order}. {stop.poi_name}</span>
                      </div>
                    </button>
                  </li>
                ))}
              </ol>

              {/* Strengths & Trade-offs */}
              {(plan.strengths.length > 0 || plan.trade_offs.length > 0) && (
                <div className="mt-3 space-y-1 border-t border-[var(--border)] pt-2 text-[11px]">
                  {plan.strengths.slice(0, 1).map((s, i) => (
                    <p key={i} className="flex items-start gap-1 text-emerald-800 dark:text-emerald-300">
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{s}</span>
                    </p>
                  ))}
                  {plan.trade_offs.map((tr, i) => (
                    <p key={i} className="text-[var(--text-muted)]">• {en ? 'Trade-off' : 'Đánh đổi'}: {tr}</p>
                  ))}
                </div>
              )}

              {/* Actions */}
              <div className="mt-3 flex flex-col gap-1.5">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    emitM4SelectionEvent(buildM4SelectionForPlan(plan))
                    onSelectPlan?.(plan)
                  }}
                  className="rounded-xl border border-[var(--border)] px-3 py-2 text-xs font-semibold text-[var(--text-main)] hover:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-500 disabled:opacity-50"
                >
                  {en ? 'Inspect on 2D/3D Map (M4)' : 'Đồng bộ & xem trên bản đồ 2D/3D'}
                </button>
                {onHoldPlan && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onHoldPlan(plan)}
                    className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-700 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-800 focus:outline-none focus:ring-2 focus:ring-emerald-500 disabled:opacity-50"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                    {bookedCount > 0
                      ? (en ? `Confirm & hold ${bookedCount} slot(s) (15m)` : `Xác nhận & giữ ${bookedCount} ca (15 phút)`)
                      : (en ? 'Confirm & save itinerary' : 'Xác nhận & lưu lịch trình')}
                  </button>
                )}
              </div>
            </article>
          )
        })}
      </div>
    </section>
  )
}
