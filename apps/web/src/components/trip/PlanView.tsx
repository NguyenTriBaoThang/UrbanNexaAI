import { useEffect, useRef, type CSSProperties, type ReactNode, type RefObject } from 'react'
import { ChevronLeft, ChevronRight, ImageOff, Play, X } from 'lucide-react'
import goongjs from '@goongmaps/goong-js'
import type { Itinerary, Place } from '../../api/trips'
import { useTranslation } from '../../i18n'
import { clockText, dayMarks, stay } from './journey'
import { nextStop, stayOf, type Selected } from './place'
import PlaceCard, { loadPhotos, photosOf } from './PlaceCard'
import { legText } from './stopFacts'
import { hideLabels, useStage } from './useStage'

const OVERVIEW_MS = 1000
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches

type Props = {
  map: RefObject<any>; ready: boolean; stage: RefObject<HTMLDialogElement | null>; itinerary: Itinerary; places: Record<string, Place>
  stops: { day: number; stop: number }[]; day: number; selected: Selected; onSelect(selected: Selected): void
  acts?(day: number, stop: number): ReactNode; onPlay?(): void; onClose(): void
}

/** The itinerary over the whole screen: its stops, the map that flies to each of them, and what the place looks like. */
export default function PlanView({ map, ready, stage, itinerary, places, stops, day, selected, onSelect, acts, onPlay, onClose }: Props) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const main = useRef<HTMLButtonElement>(null)
  const top = useRef<HTMLDivElement>(null)
  const list = useRef<HTMLOListElement>(null)
  const card = useRef<HTMLDivElement>(null)
  const bar = useRef<HTMLDivElement>(null)
  const at = selected && selected !== 'stay' ? stops.findIndex((item) => item.day === selected.day && item.stop === selected.stop) : -1
  const now = stops[at]
  const visit = now && itinerary.days[now.day].stops[now.stop]
  const hotel = stayOf(itinerary, places)
  const atHotel = selected === 'stay' && hotel !== undefined
  const shown = visit ? places[visit.place_id] : atHotel ? hotel : undefined
  const today = stops.filter((item) => item.day === day).map((item) => ({ ...item, visit: itinerary.days[day].stops[item.stop], place: places[itinerary.days[day].stops[item.stop].place_id] }))
  const marks = dayMarks(today.map((item) => stay(item.visit)[0]))
  const days = [...new Set(stops.map((item) => item.day))]
  const [before, after] = [nextStop(stops, selected, -1, day), nextStop(stops, selected, 1, day)]

  useStage(stage, main, onClose, (event) => {
    if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return false
    const next = event.key === 'ArrowRight' ? after : before
    if (next) onSelect(next)
    return true
  })

  // Opened without a place: the whole day first, then the first place. Any choice made meanwhile stands.
  const intro = useRef(!shown)
  useEffect(() => {
    if (!intro.current || shown) { intro.current = false; return }
    const timer = setTimeout(() => { if (intro.current && after) onSelect(after); intro.current = false }, still() ? 0 : OVERVIEW_MS)
    return () => clearTimeout(timer)
  }, [at, atHotel])

  useEffect(() => {
    if (!ready) return
    const showLabels = hideLabels(map.current)
    return () => { if (map.current) showLabels() }
  }, [ready])
  useEffect(() => {
    if (!ready) return
    const m = map.current
    m.resize()
    const { clientWidth: width, clientHeight: height } = m.getContainer()
    const wide = width >= 900
    const box = (part: RefObject<HTMLElement | null>) => part.current?.getBoundingClientRect()
    const [left, ceiling] = [wide ? box(list)?.right ?? 0 : 0, box(top)?.bottom ?? 0]
    if (shown) {
      const [right, floor] = wide ? [box(card)?.left ?? width, box(bar)?.top ?? height] : [width, box(card)?.top ?? height]
      // flyTo drops the offset when it does not animate, easeTo keeps it.
      m[still() ? 'easeTo' : 'flyTo']({ center: [shown.lon, shown.lat], zoom: 16.2, pitch: 56, bearing: at % 2 ? -14 : 18, duration: still() ? 0 : 1600,
        offset: [(left + right - width) / 2, (ceiling + floor - height) / 2] }) // the middle of what the panels leave free
      return loadPhotos(after ? places[itinerary.days[after.day].stops[after.stop].place_id] : undefined)
    }
    const bounds = new goongjs.LngLatBounds()
    for (const { lon, lat } of [...today.map(({ place }) => place), ...hotel ? [hotel] : []]) bounds.extend([lon, lat])
    m.fitBounds(bounds, { padding: { top: ceiling + 40, bottom: height - (box(bar)?.top ?? height) + 40, left: left + 50, right: 50 }, maxZoom: 15, pitch: 30, bearing: 0,
      duration: still() || intro.current ? 0 : 1200 })
  }, [ready, at, atHotel, shown ? -1 : day])

  useEffect(() => { [list, bar].forEach((part) => part.current?.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', behavior: still() ? 'auto' : 'smooth' })) }, [at])

  return <>
    <div ref={top} className="view-top">
      <div>
        <button ref={main} type="button" className="btn-line on-map" onClick={onClose}><X size={18} aria-hidden="true" />{en ? 'Close' : 'Đóng'}</button>
        {days.length > 1 && <div className="view-days" role="group" aria-label={en ? 'Days' : 'Các ngày'}>{days.map((item) => <button key={item} type="button" aria-pressed={item === day}
          onClick={() => onSelect(stops.find((stop) => stop.day === item)!)}>{en ? 'Day' : 'Ngày'} {item + 1}</button>)}</div>}
      </div>
      <div>
        <button type="button" className={shown ? 'btn-line on-map' : 'btn-plate'} aria-pressed={!shown} onClick={() => { intro.current = false; onSelect(null) }}>{en ? 'Whole day' : 'Toàn cảnh'}</button>
        {stops.length > 1 && <button type="button" className="btn-line on-map" disabled={!onPlay} onClick={onPlay}><Play size={17} aria-hidden="true" />{en ? 'Play the journey' : 'Phát hành trình'}</button>}
      </div>
    </div>

    <ol ref={list} className="view-list" aria-label={en ? `Stops of day ${day + 1}` : `Các chặng ngày ${day + 1}`}>
      {today.map((item, i) => {
        const next = today[i + 1]
        const leg = next && itinerary.days[day].legs?.find((part) => part.from_place_id === item.place.id && part.to_place_id === next.place.id)
        const photo = photosOf(item.place).find(({ sample }) => !sample)
        return <li key={item.stop}>
          <button type="button" aria-current={item.stop === now?.stop ? 'step' : undefined} onClick={() => onSelect({ day, stop: item.stop })}>
            <time>{item.visit.start_time}</time>
            <b>{item.place.name}</b>
            <span className="view-thumb"><ImageOff size={18} aria-hidden="true" />{photo && <img key={photo.url} src={photo.url} alt="" referrerPolicy="no-referrer" onError={(event) => { event.currentTarget.hidden = true }} />}</span>
          </button>
          {leg && <p>{legText(leg, locale)}</p>}
        </li>
      })}
    </ol>

    {shown && <div ref={card} className="film-card view-card" aria-live="polite">
      <PlaceCard key={at} gallery place={shown} date={visit ? itinerary.days[now.day].date : null} why={visit?.reason}
        top={visit && <p className="film-when"><b>{clockText(stay(visit)[0])} {en ? 'to' : 'đến'} {clockText(stay(visit)[1])}</b></p>}
        foot={visit && acts?.(now.day, now.stop)} />
    </div>}

    <div ref={bar} className="film-bar view-bar" role="group" aria-label={en ? 'Hours of the day' : 'Giờ trong ngày'}>
      <button type="button" aria-label={en ? 'Previous stop' : 'Chặng trước'} disabled={!before} onClick={() => onSelect(before)}><ChevronLeft size={21} aria-hidden="true" /></button>
      <div className="view-marks"><span>{today.map((item, i) => <button key={item.stop} type="button" style={{ '--at': marks[i] } as CSSProperties} aria-label={`${item.visit.start_time}, ${item.place.name}`}
        aria-current={item.stop === now?.stop ? 'step' : undefined} onClick={() => onSelect({ day, stop: item.stop })}>{item.visit.start_time}</button>)}</span></div>
      <button type="button" aria-label={en ? 'Next stop' : 'Chặng sau'} disabled={!after} onClick={() => onSelect(after)}><ChevronRight size={21} aria-hidden="true" /></button>
    </div>
  </>
}
