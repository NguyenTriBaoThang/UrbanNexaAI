import { useEffect, useRef, type ReactNode } from 'react'
import { Pin, Utensils } from 'lucide-react'
import { intentChips, mealOf, rainable, viewingOld, type Day, type DisruptionReq, type Itinerary, type Place } from '../../api/trips'
import { useTranslation } from '../../i18n'
import type { Selected } from './place'
import PlaceThumb from './PlaceThumb'
import DayTransfers from './DayTransfers'
import { leftOutText, moneyText, multiDayTotal, referenceHeading, referencePrice, totalText } from './stopFacts'

function FloodRouteNotice({ day, places }: { day: Day; places: Record<string, Place> }) {
  const { t, locale } = useTranslation()
  const chance = day.weather_forecast?.precipitation_probability_pct ?? day.rain_chance
  const amount = day.weather_forecast?.precipitation_sum_mm
  const weatherCode = day.weather_forecast?.weather_code

  const rainCode = weatherCode != null && (weatherCode >= 51 && weatherCode <= 67 || weatherCode >= 80 && weatherCode <= 82 || weatherCode >= 95)
  const forecastKnown = day.weather_forecast != null || day.rain_chance != null
  const rainExpected = rainCode || (amount ?? 0) > 0 || (chance ?? 0) >= 40

  const segments = day.legs.map((leg, index) => {
    const from = leg.from_place_id == null ? (index === 0 ? t('tripChat.originPoint') : t('tripChat.connectionPoint'))
      : places[leg.from_place_id]?.name ?? t('tripChat.connectionPoint')
    const to = leg.to_place_id == null ? t('tripChat.destinationPoint')
      : places[leg.to_place_id]?.name ?? t('tripChat.connectionPoint')
    return locale === 'en' ? `${from} to ${to}` : `${from} đến ${to}`
  })

  return (
    <div className="mt-3 border-t border-[var(--border)] pt-3 text-xs">
      <div className="font-semibold text-[var(--text-main)]">{t('weather.rainRoadTitle')}</div>
      {!forecastKnown ? (
        <p className="mt-1 text-[var(--text-muted)]">{t('weather.rainRoadNoForecast')}</p>
      ) : rainExpected ? (
        <>
          <p className="mt-1 text-[var(--text-muted)]">
            {rainCode || (amount ?? 0) > 0 || (chance ?? 0) >= 50
              ? t('weather.rainForecastLikely')
              : t('weather.rainForecastPossible')}{chance != null ? ` ${chance}%` : ''}{amount != null ? t('weather.rainAmount', { amount: amount.toFixed(1) }) : ''}.
          </p>
          <div className="mt-2 space-y-1">
            {segments.length ? segments.map((segment, index) => (
              <div key={`${index}-${segment}`} className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-[var(--bg-elevated)] px-2 py-1.5">
                <span>{segment}</span><span className="text-amber-700">{locale === 'en' ? 'Not known' : 'Chưa rõ'}</span>
              </div>
            )) : <p className="text-[var(--text-muted)]">{locale === 'en' ? 'No travel segments in itinerary to inspect.' : 'Lịch trình chưa có đoạn đường để kiểm tra.'}</p>}
          </div>
          <p className="mt-2 text-[var(--text-muted)]">
            {locale === 'en'
              ? 'There is no verified flood data for these roads yet, so flooding can be neither confirmed nor ruled out.'
              : 'Chưa có dữ liệu ngập đã xác minh cho từng chặng, nên chưa thể nói đoạn nào ngập hay không ngập.'}
          </p>
        </>
      ) : (
        <p className="mt-1 text-[var(--text-muted)]">
          {locale === 'en'
            ? 'No rain is forecast for this date. Check again before you leave, as the weather can change.'
            : 'Dự báo ngày này không mưa. Hãy xem lại trước khi đi vì thời tiết có thể đổi.'}
        </p>
      )}
    </div>
  )
}

export default function Timeline({ itinerary, places, budget, travelers, busy = false, changed = [], onDisrupt,
  versions = [], version = null, latest = null, pins = [], onView, onRestore, onPin, onExportPdf, onReplanUnderBudget,
  onOpenPlanner, selected = null, onSelect, children }: {
  itinerary: Itinerary | null; places: Record<string, Place>; budget: number | null; travelers?: number; changed?: [number, number][]
  busy?: boolean; onDisrupt?: (d: DisruptionReq) => void
  versions?: number[]; version?: number | null; latest?: number | null; pins?: number[]
  onView?: (v: number) => void; onRestore?: () => void; onPin?: (placeId: number, pinned: boolean) => void
  onExportPdf?: () => void
  onReplanUnderBudget?: () => void
  onOpenPlanner?: () => void
  selected?: Selected; onSelect?: (s: Selected) => void
  children?: ReactNode
}) {
  const { t, locale } = useTranslation()
  const root = useRef<HTMLDivElement>(null)
  useEffect(() => {
    root.current?.querySelector('[data-selected]')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [selected])
  if (!itinerary) return null
  const stay = itinerary.stay_place_id != null ? places[itinerary.stay_place_id] : undefined
  const old = viewingOld(version, latest)
  const total = multiDayTotal(itinerary, places)
  const parts = itinerary.cost_breakdown
  const en = locale === 'en'
  const labels = {
    an_uong: en ? 'Food and cafés' : 'Ăn uống và cà phê',
    tham_quan: en ? 'Visits and activities' : 'Tham quan và trải nghiệm',
    cho_o: en ? 'Accommodation' : 'Lưu trú',
    di_chuyen: en ? 'Local travel' : 'Di chuyển nội thành',
  }
  // With no known cost at all there is nothing to set against the budget.
  const remaining = budget == null || !total.vnd ? null : budget - total.vnd
  // Historical versions may contain an outdated budget warning.
  const conflicts = itinerary.conflicts.filter(c => remaining == null || c.kind !== 'over_budget')

  const getWeatherLabel = (code: number | null | undefined) => {
    if (code == null) return t('weather.conditionSky')
    const key = `weather.code${code}`
    const res = t(key)
    return res !== key ? res : `${t('weather.conditionSky')} ${code}`
  }

  // Walking costs nothing: leave the money out rather than print 0.
  const travelSummary = (day: Day) => {
    const dist = `${day.legs.reduce((a, l) => a + l.distance_km, 0).toFixed(1)} km`
    const minutes = day.legs.reduce((a, leg) => a + leg.duration_min, 0)
    const cost = day.legs.reduce((a, l) => a + l.cost, 0)
    const base = cost ? t('tripChat.travelSummary', { dist, cost: moneyText(cost, locale) }) : t('tripChat.travelDistance', { dist })
    return minutes ? `${base} · ${minutes} ${en ? 'min' : 'phút'}` : base
  }

  return (
    <div ref={root} className="min-h-0 flex-1 overflow-y-auto p-4">
      {children}
      {(versions.length > 1 || (version != null && onExportPdf)) && (
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          {versions.length > 1 && (
            <nav aria-label={t('itinerary.versionHistory')} className="flex flex-wrap items-center gap-1 text-xs">
              {versions.map((v) => (
                <span key={v} className="flex items-center gap-1">
                  <button disabled={busy} aria-current={v === version ? 'true' : undefined} onClick={() => onView?.(v)}
                    className={`rounded px-2 py-1.5 ${v === version ? 'bg-emerald-700 text-white' : 'hover:bg-stone-200'}`}>
                    {locale === 'en' ? `Version ${v}` : `Bản ${v}`}
                  </button>
                </span>
              ))}
            </nav>
          )}
          {version != null && onExportPdf && (
            <button type="button" disabled={busy} onClick={onExportPdf}
              className="rounded-lg border border-[var(--border)] px-2.5 py-1 text-xs font-medium text-[var(--text-main)] hover:bg-[var(--bg-surface)] disabled:opacity-50">
              {t('quote.print')}
            </button>
          )}
        </div>
      )}
      {old && (
        <div role="status" className="mb-3 flex flex-wrap items-center gap-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
          <span>{locale === 'en' ? `Viewing version ${version}` : `Đang xem bản ${version}`}</span>
          <button disabled={busy} onClick={onRestore}
            className="rounded bg-amber-600 px-2 py-0.5 text-white disabled:opacity-50">
            {locale === 'en' ? 'Restore this version' : 'Quay lại bản này'}
          </button>
          <button disabled={busy} onClick={() => latest != null && onView?.(latest)}
            className="rounded border border-amber-600 px-2 py-0.5 disabled:opacity-50">
            {locale === 'en' ? 'To latest version' : 'Về bản mới nhất'}
          </button>
        </div>
      )}
      <div className="mb-3 rounded-xl bg-[var(--bg-surface)] p-3 shadow-sm">
        <div className="text-sm text-[var(--text-muted)]">{t('chat.estTotalCost')}</div>
        {/* The label above already says it is an estimate; what the figure leaves out goes under it in small type. */}
        <div className="trip-total">{totalText(total.vnd ? { vnd: total.vnd, estimated: false, unknown: 0 } : total, locale)}</div>
        {total.vnd > 0 && total.unknown > 0 && <div className="text-xs text-[var(--text-muted)]">{leftOutText(total.unknown, locale).replace(/^./, (c) => c.toUpperCase())}</div>}
        <div className="text-xs text-[var(--text-muted)]">{referenceHeading(locale)}</div>
        {budget != null && <div className="text-xs text-[var(--text-muted)]">{t('tripChat.budget', { amount: moneyText(budget, locale) })}, {locale === 'en' ? 'excludes city transit' : 'chưa gồm vé đến/rời thành phố'}</div>}
        {budget != null && budget > 0 && total.vnd > 0 && (
          <meter className="journal-budget" min={0} max={budget} value={Math.min(budget, itinerary.total_cost)}
            aria-label={locale === 'en' ? 'Estimated group cost' : 'Chi phí dự kiến của nhóm'}
            aria-valuetext={totalText(total, locale)} data-within={itinerary.total_cost < budget} />
        )}
        {parts && total.vnd > 0 && (
          <details className="my-2 border-y border-[var(--border)] text-sm">
            <summary className="cursor-pointer py-2 font-medium focus-visible:outline-offset-2">
              {en ? 'Cost breakdown' : 'Chi tiết chi phí'}
              {travelers != null && ` · ${travelers} ${en ? (travelers === 1 ? 'traveler' : 'travelers') : 'người'}`}
            </summary>
            <dl className="mb-2 space-y-1.5 pt-2 text-xs">
              {(Object.keys(labels) as (keyof typeof labels)[]).map((key) => parts[key] > 0 && (
                <div key={key} className="flex justify-between gap-2">
                  <dt>{labels[key]}</dt>
                  <dd className="shrink-0 font-medium tabular-nums">{moneyText(parts[key], locale)}</dd>
                </div>
              ))}
              {travelers != null && travelers > 1 && !total.unknown && (
                <div className="flex justify-between gap-2 border-t border-[var(--border)] pt-2">
                  <dt>{en ? 'Average per traveler' : 'Bình quân mỗi người'}</dt>
                  <dd className="shrink-0 font-semibold tabular-nums">{moneyText(Math.round(total.vnd / travelers), locale)}</dd>
                </div>
              )}
            </dl>
            {parts.di_chuyen > 0 && <p className="mb-2 text-xs text-[var(--text-muted)]">
              {en ? 'Local travel includes rental or parking where applicable.' : 'Di chuyển đã gồm tiền thuê hoặc gửi xe nếu có.'}
            </p>}
          </details>
        )}
        {remaining != null && (remaining > 0 && total.unknown > 0 ? (
          <p className="mt-1 text-sm text-[var(--text-muted)]" role="status">
            {en ? 'Some prices are missing. The final balance is unknown.' : 'Còn khoản chưa rõ giá nên chưa thể xác định số tiền còn dư.'}
          </p>
        ) : remaining > 0 ? (
          <p className="mt-1 text-sm font-medium text-[var(--text-main)]">
            {t('tripChat.budgetLeft', { amount: moneyText(remaining, locale) })}
          </p>
        ) : (
          <div role="status" className="mt-2 rounded-lg bg-amber-50 p-2 text-sm text-amber-950">
            <p>{remaining < 0 ? t('tripChat.budgetExceeded', { amount: moneyText(-remaining, locale) }) : t('tripChat.budgetReached')}</p>
            {!old && onReplanUnderBudget && (
              <button type="button" disabled={busy} onClick={onReplanUnderBudget}
                className="mt-2 rounded-lg bg-emerald-700 px-3 py-1.5 text-white disabled:opacity-50">
                {t('tripChat.replanUnderBudget')}
              </button>
            )}
          </div>
        ))}
        {stay && (
          <button type="button" onClick={() => onSelect?.('stay')}
            className={`mt-1 block text-left text-xs hover:underline ${selected === 'stay' ? 'font-semibold text-[var(--text-main)]' : ''}`}>
            {t('tripChat.accommodation', { name: stay.name })}
          </button>
        )}
        {intentChips(itinerary, locale).length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-1 text-xs">
            {intentChips(itinerary, locale).map((c) => (
              <span key={c.label}
                className={`rounded-md px-2 py-0.5 ${c.ok ? 'bg-emerald-100 text-emerald-800' : 'bg-stone-200 text-[var(--text-muted)]'}`}>
                {c.ok ? c.label : (locale === 'en' ? `Missing: ${c.label}` : `Chưa có: ${c.label}`)}
              </span>
            ))}
            {itinerary.retention != null && (
              <span className="ml-1 text-[var(--text-muted)]">{t('tripChat.retainGoal', { pct: Math.round(itinerary.retention * 100) })}</span>
            )}
          </div>
        )}
        {onOpenPlanner && (
          <button type="button" onClick={onOpenPlanner}
            className="mt-3 inline-flex items-center gap-2 rounded-lg bg-emerald-700 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-800">
            {t('tripChat.openInPlanner')}
          </button>
        )}
      </div>
      {conflicts.length > 0 && (
        <ul className="mb-3 space-y-1 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {conflicts.map((c, i) => <li key={i}>{c.message}</li>)}
        </ul>
      )}
      {itinerary.days.map((day, i) => (
        <section key={i} className="mb-4">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h2 className="font-semibold">
              {t('tripChat.dayTitle', { day: i + 1 })}{day.date && `, ${day.date}`}{day.rain_chance != null && `, ${locale === 'en' ? `rain ${day.rain_chance}%` : `mưa ${day.rain_chance}%`}`}
            </h2>
            {!old && onDisrupt && rainable(day, places, pins) && (
              <button type="button" disabled={busy} onClick={() => onDisrupt({ kind: 'rain', day_index: i })}
                className="rounded border border-sky-300 px-2 py-0.5 text-xs text-sky-800 hover:bg-sky-50 disabled:opacity-40">
                {t('weather.rainSimulation')}
              </button>
            )}
          </div>
          <div className="mb-2 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-3 text-xs">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-semibold text-[var(--text-main)]">
                  {t('weather.forecastTitle')}{day.weather_forecast?.location && `, ${day.weather_forecast.location}`}
                </div>
                {day.weather_forecast ? (
                  <p className="mt-1 text-[var(--text-muted)]">
                    {getWeatherLabel(day.weather_forecast.weather_code)}
                    {day.weather_forecast.temperature_2m_min_c != null && day.weather_forecast.temperature_2m_max_c != null
                      && `, ${Math.round(day.weather_forecast.temperature_2m_min_c)}–${Math.round(day.weather_forecast.temperature_2m_max_c)}°C`}
                    {', '}{locale === 'en' ? `rain ${day.weather_forecast.precipitation_probability_pct}%` : `mưa ${day.weather_forecast.precipitation_probability_pct}%`}
                    {day.weather_forecast.precipitation_sum_mm != null && (locale === 'en' ? `, about ${day.weather_forecast.precipitation_sum_mm.toFixed(1)} mm` : `, khoảng ${day.weather_forecast.precipitation_sum_mm.toFixed(1)} mm`)}
                  </p>
                ) : !day.date ? (
                  <p className="mt-1 text-[var(--text-muted)]">
                    {t('weather.forecastNoDate')}
                  </p>
                ) : day.rain_chance != null ? (
                  <p className="mt-1 text-[var(--text-muted)]">{t('weather.rainChanceOnly', { chance: day.rain_chance })}</p>
                ) : (
                  <p className="mt-1 text-[var(--text-muted)]">{t('weather.forecastUnavailable')}</p>
                )}
              </div>
            </div>
            <FloodRouteNotice day={day} places={places} />
          </div>
          <ol className="space-y-2">
            {day.stops.map((s, j) => {
              const p = places[s.place_id]
              const meal = mealOf(p?.kind, s.start_time, locale)
              const pinned = pins.includes(s.place_id)
              const on = selected !== null && selected !== 'stay' && selected.day === i && selected.stop === j
              return (
              <li key={j} data-selected={on || undefined} onClick={() => onSelect?.({ day: i, stop: j })}
                className={`flex cursor-pointer gap-3 rounded-xl border p-2.5 text-sm ${
                  pinned ? 'border-[var(--border)] bg-[var(--bg-surface)]' : 'border-[var(--border)] bg-[var(--bg-surface)]'} ${
                  on ? 'outline-2 outline-offset-1 outline-marigold' : ''} ${
                  changed.some(([d, k]) => d === i && k === j) ? 'ring-2 ring-amber-400' : ''}`}>
                <PlaceThumb kind={p?.kind ?? ''} photo={p?.photo_url} />
                <div className="min-w-0 flex-1">
                  {meal && <div className="mb-0.5 inline-flex items-center gap-1.5 text-xs font-medium text-amber-700"><Utensils size={13} aria-hidden="true" /> {meal}</div>}
                  <div className="flex flex-wrap justify-between gap-x-2 gap-y-1">
                    <button type="button" className="min-w-0 break-words text-left font-semibold"
                      onClick={(e) => { e.stopPropagation(); onSelect?.({ day: i, stop: j }) }}>
                      <span className="tabular-nums">{s.start_time} · {s.duration_min} {en ? 'min' : 'phút'}</span><br />{p?.name}
                    </button>
                    <span className="shrink-0 tabular-nums">{referencePrice(s.est_cost, p?.kind ?? '', locale, false)}</span>
                  </div>
                  <p className="mt-0.5 text-xs text-[var(--text-muted)]">{s.reason}</p>
                  {p?.rank_position != null && (
                    <p className="mt-1 text-sm text-[var(--text-muted)]">{t('tripChat.rankPosition', { rank: p.rank_position, total: p.rank_candidate_count ?? '?' })}</p>
                  )}
                  {!old && (onPin || (onDisrupt && on)) && (
                    <div className="mt-2 flex flex-wrap gap-2 text-xs" onClick={(e) => e.stopPropagation()}>
                      {onPin && (
                        <button type="button" disabled={busy} aria-pressed={pinned}
                          title={pinned ? t('tripChat.unpinTooltip') : t('tripChat.pinTooltip')}
                          onClick={() => onPin(s.place_id, !pinned)}
                          className={`inline-flex items-center gap-1 rounded border px-2.5 py-1.5 disabled:opacity-40 ${
                            pinned ? 'border-[var(--border)] bg-emerald-700 text-white' : 'border-stone-300 hover:bg-[var(--bg-elevated)]'}`}>
                          <Pin size={13} aria-hidden="true" /> {pinned ? t('tripChat.pinned') : t('tripChat.pin')}
                        </button>
                      )}
                      {onDisrupt && on && (['closed', 'disliked'] as const).map((k) => (
                        <button key={k} type="button" disabled={busy || pinned}
                          title={pinned ? (locale === 'en' ? 'Unpin to swap' : 'Bỏ ghim để đổi') : undefined}
                          onClick={() => onDisrupt({ kind: k, day_index: i, stop_index: j })}
                          className="rounded border border-stone-300 px-2.5 py-1.5 hover:bg-[var(--bg-elevated)] disabled:opacity-40">
                          {k === 'closed' ? t('tripChat.reportClosed') : t('tripChat.swapPlace')}
                        </button>
                      ))}
                      {onDisrupt && on && (
                        <span className="flex items-center gap-1">
                          {t('tripChat.imLate')}
                          {[15, 30, 60].map((m) => (
                            <button key={m} type="button" disabled={busy}
                              onClick={() => onDisrupt({ kind: 'late', day_index: i, stop_index: j, minutes: m })}
                              className="rounded border border-stone-300 px-2.5 py-1.5 hover:bg-[var(--bg-elevated)] disabled:opacity-40">
                              {m} {locale === 'en' ? 'min' : 'phút'}
                            </button>
                          ))}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              </li>
              )
            })}
          </ol>
          {day.legs.length > 0 && (
            <details className="mt-2 text-sm">
              <summary className="cursor-pointer py-2 font-medium">{travelSummary(day)}</summary>
              <DayTransfers day={day} places={places} />
            </details>
          )}
        </section>
      ))}
    </div>
  )
}
