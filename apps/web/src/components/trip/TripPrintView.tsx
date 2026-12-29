import { useTranslation } from '../../i18n'
import { openToday, starsText } from './place'
import { legText, referenceHeading, roomPrice, stayText, stopPrice, totalText } from './stopFacts'
import type { TripPrintModel } from './tripPrint'

export default function TripPrintView({ model }: { model: TripPrintModel }) {
  const { locale } = useTranslation()
  const tr = (vi: string, en: string) => locale === 'en' ? en : vi
  const { stay } = model
  const nights = stay && stayText(stay, model.days.length, model.travelers, locale)
  return (
    <article className="trip-print" aria-label={tr('Bản in lịch trình', 'Printable itinerary')}>
      <header className="print-trip-header">
        <p>{tr('Lịch trình từ UrbanNexaAI', 'Itinerary from UrbanNexaAI')}</p>
        <h1>{model.destination}</h1>
        {model.version != null && <p>{tr('Bản', 'Version')} {model.version}</p>}
        <p>{tr('Xuất lúc', 'Exported')} {new Date(model.exportedAt).toLocaleString(tr('vi-VN', 'en-US'))}</p>
      </header>

      <section className="print-trip-overview" aria-label={tr('Tổng quan chi phí', 'Cost overview')}>
        {stay && <p><strong>{tr('Chỗ ở', 'Accommodation')}:</strong> {[stay.name, starsText(stay, locale), stay.address || stay.area].filter(Boolean).join(', ')}</p>}
        {nights?.rooms && <p>{[nights.rooms, roomPrice(stay!, locale), nights.total].filter(Boolean).join('. ')}</p>}
        <p><strong>{tr('Tổng chi phí', 'Total cost')}:</strong> {totalText(model.total, locale)}</p>
        {!stay && model.days.length > 1 && <p>{tr('Tổng này chưa gồm tiền chỗ ở.', 'This total leaves out a place to stay.')}</p>}
        {model.unchecked && <p>{referenceHeading(locale)}</p>}
      </section>

      {model.conflicts.length > 0 && (
        <section className="print-trip-conflicts" aria-label={tr('Xung đột lịch trình', 'Itinerary conflicts')}>
          <h2>{tr('Xung đột', 'Conflicts')}</h2>
          <ul>{model.conflicts.map((conflict, index) => <li key={index}>{conflict}</li>)}</ul>
        </section>
      )}

      {model.days.map((day, dayIndex) => (
        <section className="print-trip-day" key={dayIndex}>
          <h2 className="print-trip-day-title">
            {tr('Ngày', 'Day')} {dayIndex + 1}{day.date && <>, <time dateTime={day.date}>{new Date(`${day.date}T00:00:00Z`).toLocaleDateString(tr('vi-VN', 'en-GB'), { weekday: 'long', day: 'numeric', month: 'numeric', year: 'numeric', timeZone: 'UTC' })}</time></>}
          </h2>
          {day.stops.length > 0 ? (
            <ol className="print-trip-stops">
              {day.stops.map((stop, stopIndex) => (
                <li className="print-trip-stop" key={`${stop.startTime}-${stopIndex}`}>
                  <div className="print-trip-stop-heading">
                    <strong>{stop.startTime} {stop.placeName}</strong>
                    <span>{stopPrice({ est_cost: stop.cost, cost_basis: stop.basis }, stop.kind, locale)}</span>
                  </div>
                  <p>{stop.reason}</p>
                  <p>{[`${stop.minutes} ${tr('phút', 'min')}`, stop.place && openToday(stop.place.open_hours, day.date, locale, stop.place.hours_known)].filter(Boolean).join('. ')}</p>
                </li>
              ))}
            </ol>
          ) : <p>{tr('Chưa có điểm dừng trong ngày này.', 'No stops on this day.')}</p>}

          {day.legs.length > 0 && (
            <ul className="print-trip-legs" aria-label={tr(`Các chặng di chuyển ngày ${dayIndex + 1}`, `Travel legs on day ${dayIndex + 1}`)}>
              {day.legs.map((leg, legIndex) => (
                <li key={legIndex}>
                  {leg.fromLabel} {tr('đến', 'to')} {leg.toLabel}: {legText(leg.leg, locale)}
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </article>
  )
}
