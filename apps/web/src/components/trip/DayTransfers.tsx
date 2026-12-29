import type { Day, Place } from '../../api/trips'
import { useTranslation } from '../../i18n'
import { moneyText } from './stopFacts'

/** Keep every leg, including transfers to and from lodging or a terminal, in server order. */
export default function DayTransfers({ day, places }: { day: Day; places: Record<string, Place> }) {
  const { locale, t } = useTranslation()
  const en = locale === 'en'
  const modes: Record<string, string> = {
    walk: en ? 'Walk' : 'Đi bộ', 'xe-may': en ? 'Motorbike' : 'Xe máy',
    'o-to': en ? 'Car' : 'Ô tô', grab: 'Grab',
  }
  return (
    <ol className="trip-transfers">
      {day.legs.map((leg, index) => {
        const from = leg.from_place_id == null ? t('tripChat.originPoint') : places[leg.from_place_id]?.name
        const to = leg.to_place_id == null ? t('tripChat.destinationPoint') : places[leg.to_place_id]?.name
        return (
          <li key={index}>
            <div>{from ?? '…'} → {to ?? '…'}</div>
            <span>{modes[leg.mode] ?? leg.mode} · {leg.distance_km.toLocaleString(en ? 'en-US' : 'vi-VN')} km
              {' · '}{leg.duration_min} {en ? 'min' : 'phút'}{leg.cost > 0 && ` · ${moneyText(leg.cost, locale)}`}</span>
          </li>
        )
      })}
    </ol>
  )
}
