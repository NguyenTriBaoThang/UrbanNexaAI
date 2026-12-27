import { useTranslation } from '../../i18n'
import { moneyText, referenceHeading, referencePrice, totalText } from './stopFacts'
import type { TripPrintModel } from './tripPrint'

export default function TripPrintView({ model }: { model: TripPrintModel }) {
  const { locale } = useTranslation()
  const tr = (vi: string, en: string) => locale === 'en' ? en : vi
  return (
    <article className="trip-print" aria-label={tr('Bản in lịch trình', 'Printable itinerary')}>
      <header className="print-trip-header">
        <p>{tr('Lịch trình từ UrbanNexaAI', 'Itinerary from UrbanNexaAI')}</p>
        <h1>{model.destination}</h1>
        <p>{tr('Bản', 'Version')} {model.version}</p>
        <p>{tr('Xuất lúc', 'Exported')} {new Date(model.exportedAt).toLocaleString(tr('vi-VN', 'en-US'))}</p>
      </header>

      <section className="print-trip-overview" aria-label={tr('Tổng quan chi phí', 'Cost overview')}>
        {model.stayName && <p><strong>{tr('Chỗ ở', 'Accommodation')}:</strong> {model.stayName}</p>}
        <p><strong>{tr('Tổng chi phí', 'Total cost')}:</strong> {totalText(model.total, locale)}</p>
        <p>{referenceHeading(locale)}</p>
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
            {tr('Ngày', 'Day')} {dayIndex + 1}{day.date && <>, <time dateTime={day.date}>{day.date}</time></>}
          </h2>
          {day.stops.length > 0 ? (
            <ol className="print-trip-stops">
              {day.stops.map((stop, stopIndex) => (
                <li className="print-trip-stop" key={`${stop.startTime}-${stopIndex}`}>
                  <div className="print-trip-stop-heading">
                    <strong>{stop.startTime} {stop.placeName}</strong>
                    <span>{referencePrice(stop.cost, stop.kind, locale, false)}</span>
                  </div>
                  <p>{stop.reason}</p>
                </li>
              ))}
            </ol>
          ) : <p>{tr('Chưa có điểm dừng trong ngày này.', 'No stops on this day.')}</p>}

          {day.legs.length > 0 && (
            <ul className="print-trip-legs" aria-label={tr(`Các chặng di chuyển ngày ${dayIndex + 1}`, `Travel legs on day ${dayIndex + 1}`)}>
              {day.legs.map((leg, legIndex) => (
                <li key={legIndex}>
                  {leg.fromLabel} {tr('đến', 'to')} {leg.toLabel}: {leg.mode}, {leg.distanceKm} km, {leg.durationMin} {tr('phút', 'min')}{leg.cost > 0 && `, ${moneyText(leg.cost, locale)}`}
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </article>
  )
}
