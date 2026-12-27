import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { apiErrorMessage, getMyCompletedItineraries, type MyItinerarySummary } from '../api/client'
import { totalText, tripTotal } from '../components/trip/stopFacts'
import { useTranslation } from '../i18n'

function formatDate(value: string | null | undefined, locale: string) {
  if (!value) return locale === 'en' ? 'Date not set' : 'Chưa có ngày'
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat(locale === 'en' ? 'en-US' : 'vi-VN', {
    dateStyle: 'medium',
    timeZone: 'Asia/Ho_Chi_Minh',
  }).format(date)
}

export function TripHistoryPage() {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const [items, setItems] = useState<MyItinerarySummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    getMyCompletedItineraries()
      .then((rows) => { if (active) setItems(rows) })
      .catch((reason: unknown) => {
        if (active) setError(apiErrorMessage(reason, locale))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [locale, reloadKey])

  const totals = useMemo(() => ({
    stops: items.reduce((sum, trip) => sum + (trip.stop_count ?? 0), 0),
    spend: {
      vnd: items.reduce((sum, trip) => sum + trip.estimated_cost_vnd, 0),
      estimated: items.some((trip) => trip.cost_estimated),
      unknown: items.reduce((sum, trip) => sum + trip.unknown_price_count, 0),
    },
  }), [items])

  return (
    <main className="page-wrap">
      <header className="page-head">
        <h1>{en ? 'Trips you have completed' : 'Hành trình đã hoàn tất'}</h1>
        {items.length > 0 && <p>{en
          ? `${items.length} trips and ${totals.stops} places. Cost in total: ${totalText(totals.spend, locale)}.`
          : `${items.length} chuyến đi, ${totals.stops} địa điểm. Tổng chi phí: ${totalText(totals.spend, locale)}.`}</p>}
      </header>

      {error && <div className="inline-alert-3d" role="alert">
        <span>{error}</span>
        <button type="button" className="btn-line" onClick={() => setReloadKey((key) => key + 1)}>{en ? 'Try again' : 'Thử lại'}</button>
      </div>}

      {loading ? (
        <div className="past-load skeleton" role="status" aria-label={en ? 'Loading your completed trips' : 'Đang tải hành trình đã hoàn tất'} />
      ) : error ? null : items.length === 0 ? (
        <section className="places-empty-box">
          <h2>{en ? 'No completed trips yet' : 'Bạn chưa có hành trình hoàn tất'}</h2>
          <p>{en
            ? 'When you finish a trip and mark it complete, it will be kept here.'
            : 'Sau chuyến đi, hãy đánh dấu hoàn tất. Lịch trình sẽ được giữ lại ở đây.'}</p>
          <Link to="/planner" className="btn-mark">{en ? 'Plan a trip' : 'Lập lịch trình'}</Link>
        </section>
      ) : (
        <ol className="past-trips">
          {items.map((trip) => {
            const stopNames = trip.stop_names ?? []
            const place = trip.destination_label || trip.city || (en ? 'Ho Chi Minh City' : 'TP. Hồ Chí Minh')
            const count = trip.stop_count ?? stopNames.length
            const facts = [
              en ? `${count} places` : `${count} địa điểm`,
              trip.group_size ? (en ? `${trip.group_size} travelers` : `${trip.group_size} người`) : null,
              tripTotal(trip, locale),
            ].filter(Boolean)
            return (
              <li key={trip.id}>
                <h2><span className="plate">{formatDate(trip.planned_date, locale)}</span></h2>
                <div>
                  <h3><Link to={`/itinerary/${trip.id}`}>{place}</Link></h3>
                  <p className="past-facts">{facts.map((fact) => <span key={fact}>{fact}</span>)}</p>
                  {stopNames.length > 0 && <ol className="route-line">{stopNames.map((name, index) => <li key={index}>{name}</li>)}</ol>}
                  <Link to={`/itinerary/${trip.id}`} className="btn-line">{en ? 'View trip and leave a review' : 'Xem lại và đánh giá'}</Link>
                </div>
              </li>
            )
          })}
        </ol>
      )}
    </main>
  )
}
