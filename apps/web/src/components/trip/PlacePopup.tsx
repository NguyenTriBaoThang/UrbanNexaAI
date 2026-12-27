import { type Place } from '../../api/trips'
import { useTranslation } from '../../i18n'
import { kindStyle, openToday } from './place'
import PlaceThumb from './PlaceThumb'
import LocationConditions from './LocationConditions'
import { referencePrice } from './stopFacts'

export default function PlacePopup({ place, date, pinned, onPin }: {
  place: Place; date: string | null; pinned: boolean; onPin?: (pinned: boolean) => void
}) {
  const { locale } = useTranslation()
  const hours = place.kind === 'cho-o' ? null : openToday(place.open_hours, date)
  return (
    <div className="max-h-[70vh] w-[min(22rem,calc(100vw-2rem))] overflow-y-auto bg-[var(--bg-surface)] font-sans text-[var(--text-main)]">
      <PlaceThumb kind={place.kind} photo={place.photo_url} className="h-24 w-full" />
      <div className="grid gap-2 p-3">
        <h3 className="pr-8 text-lg font-bold leading-snug">{place.name}</h3>
        <div className="flex flex-wrap gap-x-4 gap-y-0.5 text-sm tabular-nums text-[var(--text-muted)]">
          <span>{kindStyle(place.kind).label}</span>
          <span>{referencePrice(place.price, place.kind, locale)}</span>
          <span>{place.outdoor ? 'Ngoài trời' : 'Trong nhà'}</span>
          {hours && <span className="font-semibold text-[var(--text-main)]">{hours}</span>}
        </div>
        {place.description && <p className="text-sm leading-relaxed text-[var(--text-muted)]">{place.description}</p>}
        <LocationConditions latitude={place.lat} longitude={place.lon} />
        {place.rank_position != null && <p className="text-sm text-[var(--text-muted)]">Gợi ý thứ {place.rank_position}{place.rank_candidate_count != null && ` trong ${place.rank_candidate_count} địa điểm`}</p>}
        {onPin && (
          <button type="button" aria-pressed={pinned} onClick={() => onPin(!pinned)}
            className={pinned ? 'btn-plate' : 'btn-line'}>
            {pinned ? 'Bỏ ghim' : 'Ghim vào lịch trình'}
          </button>
        )}
      </div>
    </div>
  )
}
