import { useState, type ReactNode } from 'react'
import type { Place, PlacePhoto } from '../../api/trips'
import { useTranslation } from '../../i18n'
import { kindName, openToday } from './place'
import { stopPrice } from './stopFacts'

export const photosOf = (place: Place): PlacePhoto[] =>
  place.details?.photos?.length ? place.details.photos : place.photo_url ? [{ url: place.photo_url, source_url: null, credit: null, license: null }] : []

/** Dishes and things to do, without what the name or the kind already says: "cà phê" is no news about a café. */
function mentioned(place: Place): string {
  const known = `${place.name} ${kindName(place.kind, 'vi')}`.toLowerCase()
  const dishes = place.details?.dishes ?? []
  return dishes.filter((dish) => !known.includes(dish.toLowerCase()) && !dishes.some((other) => other !== dish && other.includes(dish))).slice(0, 4).join(', ')
}

/** Everything a trip knows about a place: photos, name, facts, then where it all comes from. `top` stands above the name, `children` below the facts. */
export default function PlaceCard({ place, date, why, top, children }: { place: Place; date: string | null; why?: string; top?: ReactNode; children?: ReactNode }) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const [dead, setDead] = useState<string[]>([])
  const photos = photosOf(place).filter(({ url }) => !dead.includes(url)).slice(0, 3)
  const credits = photos.filter((photo, i) => photo.source_url && photos.findIndex((other) => other.source_url === photo.source_url) === i)
  const facts = [
    [en ? 'Hours' : 'Giờ', place.kind === 'cho-o' ? null : openToday(place.open_hours, date, locale, place.hours_known)],
    [en ? 'Price' : 'Giá', stopPrice({ est_cost: place.price, cost_basis: place.price_basis }, place.kind, locale) + (place.price > 0 ? (en ? ' per person' : '/người') : '')],
  ]
  // Visitors' words are only kept in Vietnamese. Without a street the catalog repeats the district.
  const notes = [
    [en ? 'Address' : 'Địa chỉ', place.address !== place.area && place.address],
    [en ? 'Often mentioned' : 'Hay được nhắc', mentioned(place)],
    [en ? 'Tip' : 'Mẹo', place.details?.tips?.[0]],
    [en ? 'Good to know' : 'Lưu ý', place.details?.cautions?.[0]],
  ]
  return (
    <article className="stop-card">
      {photos.length > 0 && <div className="stop-photos" data-count={photos.length}>{photos.map(({ url }) =>
        <img key={url} src={url} alt="" referrerPolicy="no-referrer" onError={() => setDead((old) => [...old, url])} />)}</div>}
      <div className="stop-text">
        {top}
        <h2>{place.name}</h2>
        <p className="stop-kind">{[kindName(place.kind, locale), place.outdoor ? (en ? 'outdoors' : 'ngoài trời') : (en ? 'indoors' : 'trong nhà'), place.area].filter(Boolean).join(', ')}</p>
        {why && <p>{why}</p>}
        {place.description && <p lang="vi">{place.description}</p>}
        <dl>
          {facts.filter(([, text]) => text).map(([term, text]) => <div key={term as string} className="stop-fact"><dt>{term}</dt><dd>{text}</dd></div>)}
          {notes.filter(([, text]) => text).map(([term, text]) => <div key={term as string}><dt>{term}</dt><dd lang="vi">{text}</dd></div>)}
        </dl>
        {children}
        {(place.trust || credits.length > 0) && <p className="stop-source">
          {place.trust && <span>{en ? 'Information: ' : 'Thông tin: '}{place.trust[locale].charAt(0).toLowerCase() + place.trust[locale].slice(1)}</span>}
          {credits.length > 0 && <span>{en ? 'Photos: ' : 'Ảnh: '}{credits.map(({ source_url, credit, license }, i) => <span key={source_url}>{i > 0 && '; '}
            <a href={source_url!} target="_blank" rel="noreferrer">{[credit, license].filter(Boolean).join(', ')}</a></span>)}</span>}
        </p>}
      </div>
    </article>
  )
}
