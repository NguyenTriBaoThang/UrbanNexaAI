import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { compareItineraries, getMyItineraries } from '../api/client'
import { useTranslation } from '../i18n'

type Trip = {
  id: string
  planned_date: string | null
  estimated_cost_vnd: number
  status: string
}

type ComparedPlan = {
  id: string
  status: string
  estimated_cost_vnd: number
  return_deadline: string
  stops: Array<{
    experience_id: string
    name: string
    start_at: string
    end_at: string
    cost_vnd: number | null
  }>
}

type Comparison = {
  first: ComparedPlan
  second: ComparedPlan
  cost_diff_vnd: number | null
  added_experience_ids: string[]
  removed_experience_ids: string[]
  order_changed: boolean
  return_deadline_diff_min: number
}

export function ComparePage() {
  const { t, locale, formatCurrency, formatDate, formatTime } = useTranslation()
  const [trips, setTrips] = useState<Trip[]>([])
  const [first, setFirst] = useState('')
  const [second, setSecond] = useState('')
  const [result, setResult] = useState<Comparison | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    getMyItineraries()
      .then((items) => {
        setTrips(items)
        setFirst(items[0]?.id || '')
        setSecond(items[1]?.id || '')
      })
      .catch(() => setError(locale === 'en'
        ? 'Please sign in to compare your saved itineraries.'
        : 'Vui lòng đăng nhập để so sánh các lịch trình đã lưu của bạn.'))
  }, [locale])

  async function compare() {
    setLoading(true)
    setError('')
    try {
      setResult((await compareItineraries(first, second)) as Comparison)
    } catch {
      setError(locale === 'en'
        ? 'Unable to compare. Please select two different itineraries.'
        : 'Không thể so sánh. Hãy chọn hai phương án lịch trình khác nhau.')
    } finally {
      setLoading(false)
    }
  }

  const tr = (vi: string, en: string) => (locale === 'en' ? en : vi)
  const options = trips.map((trip) => (
    <option key={trip.id} value={trip.id}>
      {trip.planned_date ? formatDate(trip.planned_date) : tr('Bản nháp', 'Draft')}, {formatCurrency(trip.estimated_cost_vnd)} (#{trip.id.slice(0, 8)})
    </option>
  ))
  const only = new Set([...(result?.added_experience_ids ?? []), ...(result?.removed_experience_ids ?? [])])

  return (
    <div className="page-wrap">
      <header className="page-head">
        <h1>{t('compare.headingMain')}</h1>
        <p>{t('compare.headingLead')}</p>
      </header>

      {error && <p className="inline-alert-3d" role="alert"><span>{error}</span></p>}

      {trips.length > 0 && (
        <form className="compare-pick" onSubmit={(event) => { event.preventDefault(); void compare() }}>
          <label>{t('compare.planA')}<select value={first} onChange={(e) => setFirst(e.target.value)}>{options}</select></label>
          <label>{t('compare.planB')}<select value={second} onChange={(e) => setSecond(e.target.value)}>{options}</select></label>
          <button type="submit" className="btn-mark" disabled={!first || !second || first === second || loading}>{loading ? t('compare.analyzing') : t('compare.compareDetailed')}</button>
          {first === second && first && <p>{t('compare.pickDiffWarning')}</p>}
        </form>
      )}

      {result && <>
        <dl className="compare-diff">
          <div><dt>{result.cost_diff_vnd === null ? tr('Chênh lệch chi phí', 'Cost difference') : result.cost_diff_vnd === 0 ? tr('Chi phí như nhau', 'Same cost') : result.cost_diff_vnd > 0 ? t('compare.costMoreB') : t('compare.costLessB')}</dt><dd>{result.cost_diff_vnd === null ? tr('Chưa rõ giá', 'Price unknown') : formatCurrency(Math.abs(result.cost_diff_vnd))}</dd></div>
          <div><dt>{result.return_deadline_diff_min === 0 ? tr('Giờ về như nhau', 'Same return time') : result.return_deadline_diff_min > 0 ? t('compare.returnLaterB') : t('compare.returnEarlierB')}</dt><dd>{Math.abs(result.return_deadline_diff_min)} {tr('phút', 'min')}</dd></div>
          <div><dt>{tr('Thứ tự các điểm', 'Order of stops')}</dt><dd>{result.order_changed ? t('compare.orderChanged') : t('compare.orderPreserved')}</dd></div>
        </dl>
        {only.size > 0 && <p className="compare-key">{tr('Điểm tô vàng chỉ có ở một phương án.', 'Stops marked in yellow appear in only one plan.')}</p>}
        <div className="compare-plans">
          {[result.first, result.second].map((plan, index) => (
            <section key={plan.id}>
              <h2><span className="plate">{index === 0 ? t('compare.planA') : t('compare.planB')}</span></h2>
              <p>{t('compare.totalCost', { cost: formatCurrency(plan.estimated_cost_vnd) })}. {t('compare.returnBefore', { time: formatTime(plan.return_deadline) })}.</p>
              <ol className="route-line">
                {plan.stops.map((stop) => (
                  <li key={stop.experience_id} className="is-stop">
                    <time>{formatTime(stop.start_at)}</time>
                    <strong>{only.has(stop.experience_id) ? <mark>{stop.name}</mark> : stop.name}</strong>
                    <span>{stop.cost_vnd === null ? tr('Chưa rõ giá', 'Price unknown') : formatCurrency(stop.cost_vnd)}</span>
                  </li>
                ))}
              </ol>
              <Link to={`/itinerary/${plan.id}`} className="btn-line btn-sm">{t('compare.openPlanDetails', { plan: index === 0 ? 'A' : 'B' })}</Link>
            </section>
          ))}
        </div>
      </>}
    </div>
  )
}
