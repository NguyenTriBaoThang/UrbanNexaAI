import type { Day, Place } from '../../api/trips'
import { useTranslation } from '../../i18n'
import { legText } from './stopFacts'

/** Keep every leg, including transfers to and from lodging or a terminal, in server order. */
export default function DayTransfers({ day, places }: { day: Day; places: Record<string, Place> }) {
  const { locale, t } = useTranslation()
  return (
    <ol className="trip-transfers">
      {day.legs.map((leg, index) => {
        const from = leg.from_place_id == null ? t('tripChat.originPoint') : places[leg.from_place_id]?.name
        const to = leg.to_place_id == null ? t('tripChat.destinationPoint') : places[leg.to_place_id]?.name
        return (
          <li key={index}>
            <div>{from ?? '…'} → {to ?? '…'}</div>
            <span>{legText(leg, locale)}</span>
          </li>
        )
      })}
    </ol>
  )
}
