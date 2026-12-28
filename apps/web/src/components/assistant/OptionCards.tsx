import { Check, Map as MapIcon, X } from 'lucide-react'
import { useTranslation } from '../../i18n'
import type { Itinerary, Place } from '../../api/trips'
import type { Check as Point, Option } from '../trip/assistant'
import { multiDayTotal, totalText } from '../trip/stopFacts'

/** "Fits 4 of 5" with the points that are missing by name, never a percentage. */
export function Fit({ checks, missing }: { checks: Point[]; missing: string[] }) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const met = checks.filter(({ ok }) => ok).length
  if (!checks.length && !missing.length) return null
  return (
    <div className="fit">
      {checks.length > 0 && <details>
        <summary>{en ? `Fits ${met} of ${checks.length}` : `Khớp ${met}/${checks.length}`}{met < checks.length && <span> {en ? 'missing' : 'chưa khớp'}: {checks.filter(({ ok }) => !ok).map((check) => check[locale].replace(/^./, (c) => c.toLowerCase())).join(', ')}</span>}</summary>
        <ul>{checks.map((check) => <li key={check.vi} data-ok={check.ok}>{check.ok ? <Check size={15} aria-label={en ? 'Met' : 'Khớp'} /> : <X size={15} aria-label={en ? 'Not met' : 'Chưa khớp'} />}{check[locale]}</li>)}</ul>
      </details>}
      {missing.length > 0 && <p>{en ? 'Our catalog has nothing suitable for' : 'Kho chưa có chỗ hợp cho'}: {missing.join(', ')}</p>}
    </div>
  )
}

export const endOf = (start: string, minutes: number): string => {
  const total = Number(start.slice(0, 2)) * 60 + Number(start.slice(3)) + minutes
  return `${String(Math.floor(total / 60) % 24).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

function Stops({ itinerary, places }: { itinerary: Itinerary; places: Record<string, Place> }) {
  return <ol className="option-stops">{itinerary.days[0].stops.map((stop, i) => {
    const place = places[stop.place_id]
    return <li key={i}><time>{stop.start_time}</time><div><b>{place?.name}</b>{place?.area && <span>{place.area}</span>}</div></li>
  })}</ol>
}

export function OptionCards({ options, shown, busy, onShow, onPick }: {
  options: Option[]; shown: string; busy: boolean; onShow: (id: string) => void; onPick: (option: Option) => void
}) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  return (
    <div className="options">
      {options.map((option) => {
        const stops = option.itinerary.days[0].stops
        const last = stops[stops.length - 1]
        return (
          <article key={option.id} className="option" data-shown={shown === option.id || undefined} aria-labelledby={`option-${option.id}`}>
            <header>
              <h2 tabIndex={-1} id={`option-${option.id}`}>{option.title}</h2>
              <p>{option.idea}</p>
              {option.source === 'curated' && <p className="option-source">{en ? 'Written by hand, checked again for this date' : 'Lịch có người viết sẵn, đã kiểm lại cho ngày này'}</p>}
            </header>
            <p className="option-facts"><b>{stops[0].start_time} {en ? 'to' : 'đến'} {endOf(last.start_time, last.duration_min)}</b><span>{totalText(multiDayTotal(option.itinerary, option.places), locale)}</span></p>
            <Stops itinerary={option.itinerary} places={option.places} />
            <Fit checks={option.checks} missing={option.missing} />
            <footer>
              <button type="button" className="btn-mark" disabled={busy} onClick={() => onPick(option)}>{en ? 'Pick this one' : 'Chọn lịch này'}</button>
              <button type="button" className="btn-line" aria-pressed={shown === option.id} onClick={() => onShow(option.id)}><MapIcon size={17} aria-hidden="true" />{en ? 'On the map' : 'Xem bản đồ'}</button>
            </footer>
          </article>
        )
      })}
    </div>
  )
}
