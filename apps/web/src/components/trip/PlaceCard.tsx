import { useState, type ReactNode } from 'react'
import type { Place, PlacePhoto } from '../../api/trips'
import { useTranslation } from '../../i18n'
import { labelName } from '../../insightLabels'
import { kindName, openToday, references, starsText, toldBy } from './place'
import { roomPrice, stopPrice } from './stopFacts'

export const photosOf = (place: Place): PlacePhoto[] =>
  place.details?.photos?.length ? place.details.photos : place.photo_url ? [{ url: place.photo_url, source_url: null, credit: null, license: null }] : []

/** Fetches the photos of a place one is about to see. */
export const loadPhotos = (place?: Place): void => { if (place) photosOf(place).forEach(({ url }) => { Object.assign(new Image(), { referrerPolicy: 'no-referrer', src: url }) }) }

/** Dishes and things to do, without what the name or the kind already says: "cà phê" is no news about a café. */
function mentioned(place: Place): string {
  const known = `${place.name} ${kindName(place.kind, 'vi')}`.toLowerCase()
  const dishes = place.details?.dishes ?? []
  return dishes.filter((dish) => !known.includes(dish.toLowerCase()) && !dishes.some((other) => other !== dish && other.includes(dish))).slice(0, 4).join(', ')
}

/** Everything a trip knows about a place: photos, name, facts, then where it all comes from. `top` stands above the name, `children` below the facts.
 *  With `gallery` one photo is large and the others are pressed to see them, and `foot` stays in view under the scrolling text.
 *  `short` is for a card that passes by: one tip and one line of credits in place of the stories and the references. */
export default function PlaceCard({ place, date, why, top, children, gallery, foot, short }: { place: Place; date: string | null; why?: string; top?: ReactNode; children?: ReactNode; gallery?: boolean; foot?: ReactNode; short?: boolean }) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const [dead, setDead] = useState<string[]>([])
  const [large, setLarge] = useState('')
  const photos = photosOf(place).filter(({ url }) => !dead.includes(url)).slice(0, 3)
  const shown = photos.find(({ url }) => url === large) ?? photos[0]
  const image = (url: string) => <img key={url} src={url} alt="" referrerPolicy="no-referrer" onError={() => setDead((old) => [...old, url])} />
  const sample = (gallery ? [shown] : photos).some((photo) => photo?.sample) && <span className="stop-sample">{en ? 'Sample photo, not taken here' : 'Ảnh minh họa, không chụp tại đây'}</span>
  const credits = photos.filter((photo, i) => photo.source_url && photos.findIndex((other) => other.source_url === photo.source_url) === i)
  const facts = [
    [en ? 'Hours' : 'Giờ', place.kind === 'cho-o' ? null : openToday(place.open_hours, date, locale, place.hours_known)],
    place.kind === 'cho-o' ? [place.price > 0 ? (en ? 'Reference price' : 'Giá tham khảo') : (en ? 'Price' : 'Giá'), roomPrice(place, locale, false)] : [en ? 'Price' : 'Giá', stopPrice({ est_cost: place.price, cost_basis: place.price_basis }, place.kind, locale) + (place.price > 0 ? (en ? ' per person' : '/người') : '')],
  ]
  // Visitors' words are only kept in Vietnamese. Without a street the catalog repeats the district.
  const notes = [
    [en ? 'Address' : 'Địa chỉ', place.address !== place.area && place.address],
    [en ? 'Often mentioned' : 'Hay được nhắc', mentioned(place)],
    ...(short ? [[en ? 'Tip' : 'Mẹo', place.details?.tips?.[0]], [en ? 'Good to know' : 'Lưu ý', place.details?.cautions?.[0]]] : []),
  ]
  const told = [
    [en ? 'Tips' : 'Mẹo', place.details?.tips ?? []],
    [en ? 'Good to know' : 'Cần biết', place.details?.cautions ?? []],
  ] as const
  const fits = (place.details?.fits ?? []).map((code) => labelName(code, locale)).join(', ')
  const people = toldBy(place, locale)
  const summary = place.description !== place.details?.about && place.description
  const pages = references({ ...place, details: { ...place.details, photos } }, locale)
  return (
    <article className="stop-card">
      {gallery ? <div className="stop-gallery">
        {shown ? image(shown.url) : <p>{en ? 'No photo yet' : 'Chưa có ảnh'}</p>}
        {sample}
        {photos.length > 1 && <div>{photos.map(({ url }, i) => <button key={url} type="button" aria-pressed={url === shown.url} aria-label={en ? `Photo ${i + 1}` : `Ảnh ${i + 1}`} onClick={() => setLarge(url)}>{image(url)}</button>)}</div>}
      </div> : photos.length > 0 && <div className="stop-photos" data-count={photos.length}>{photos.map(({ url }) => image(url))}{sample}</div>}
      <div className="stop-text">
        {top}
        <h2>{place.name}</h2>
        <p className="stop-kind">{[kindName(place.kind, locale), place.kind === 'cho-o' ? starsText(place, locale) : place.outdoor ? (en ? 'outdoors' : 'ngoài trời') : (en ? 'indoors' : 'trong nhà'), place.area].filter(Boolean).join(', ')}</p>
        {why && <p>{why}</p>}
        {(short ? place.description : place.details?.about) && <p lang="vi">{short ? place.description : place.details!.about}</p>}
        <dl>
          {facts.filter(([, text]) => text).map(([term, text]) => <div key={term as string} className="stop-fact"><dt>{term}</dt><dd>{text}</dd></div>)}
          {notes.filter(([, text]) => text).map(([term, text]) => <div key={term as string}><dt>{term}</dt><dd lang="vi">{text}</dd></div>)}
        </dl>
        {!short && (people || summary) && <section className="stop-told">
          <h3>{en ? 'What visitors say' : 'Lời kể của khách'}</h3>
          {people && <p className="stop-kind">{people}</p>}
          {summary && <p lang="vi">{summary}</p>}
          <dl>
            {told.filter(([, items]) => items.length > 0).map(([term, items]) => <div key={term}><dt>{term}</dt><dd><ul lang="vi">{items.map((item) => <li key={item}>{item}</li>)}</ul></dd></div>)}
            {fits && <div><dt>{en ? 'Good for' : 'Hợp với'}</dt><dd>{fits}</dd></div>}
          </dl>
        </section>}
        {children}
        {!short && pages.length > 0 && <section className="stop-refs">
          <h3>{en ? 'References' : 'Nguồn tham khảo'}</h3>
          <ul>{pages.map(({ term, text, url }, i) => <li key={i}>{term}: {url ? <a href={url} target="_blank" rel="noreferrer">{text}</a> : text}</li>)}</ul>
        </section>}
        {short && (place.trust || credits.length > 0) && <p className="stop-source">
          {place.trust && <span>{en ? 'Information: ' : 'Thông tin: '}{place.trust[locale].charAt(0).toLowerCase() + place.trust[locale].slice(1)}</span>}
          {credits.length > 0 && <span>{en ? 'Photos: ' : 'Ảnh: '}{credits.map(({ source_url, credit, license }, i) => <span key={source_url}>{i > 0 && '; '}
            <a href={source_url!} target="_blank" rel="noreferrer">{[credit, license].filter(Boolean).join(', ')}</a></span>)}</span>}
        </p>}
      </div>
      {foot && <div className="stop-foot">{foot}</div>}
    </article>
  )
}
