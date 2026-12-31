import { getTheme } from '../../theme'
import { GOONG_STYLES } from '../map/GoongTileLayer'
import { api } from '../../api/client'
import { journeyLegs, journeyTotal, plannedMode, roadText, type Road, type RoadMode } from './journey'
import { useGoongMapKey } from '../map/goongConfig'
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import axios from 'axios'
import { createPortal } from 'react-dom'
import { BedDouble, GalleryVerticalEnd, Play, X } from 'lucide-react'
import goongjs from '@goongmaps/goong-js'
import '@goongmaps/goong-js/dist/goong-js.css'
import type { Itinerary, Place } from '../../api/trips'
import { kindName, selectedPlace, stayOf, tourStops, type Selected } from './place'
import PlacePopup from './PlacePopup'
import LocationConditions from './LocationConditions'
import JourneyFilm from './JourneyFilm'
import PlanView from './PlanView'
import { VEHICLES } from './vehicles'
import { installMissingStyleImageFallback } from '../map/missingStyleImages'
import { useTranslation } from '../../i18n'

// Một màu cho mỗi ngày, đọc được trên nền bản đồ sáng; số trên biển cũng ghi ngày.
const COLORS = ['#2a639c', '#a5512e', '#2c7a55', '#a2455f', '#12707f', '#83548e']
const duration = (ms: number) => matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : ms
const GOONG_CREDIT = 'https://help.goong.io/kb/rest-api-v2/directions-rest-api-v2/directions-v2/'
const OSM_CREDIT = 'https://www.openstreetmap.org/copyright'
type Props = { center: [number, number]; searchPins: Place[]; itinerary: Itinerary | null; places: Record<string, Place>; selected: Selected; onSelect(s: Selected): void; pins: number[]
  /** The itinerary over the whole screen. The page opens it too, and gives what can be done with a stop there. */
  viewing: boolean; onView(open: boolean): void; acts?(day: number, stop: number): ReactNode }

export default function TripMap(props: Props) {
  const { t, locale } = useTranslation()
  const en = locale === 'en'
  const stage = useRef<HTMLDialogElement>(null)
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<any>(null)
  const key = useGoongMapKey()
  const [ready, setReady] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [waiting, setWaiting] = useState(0)
  const [blocked, setBlocked] = useState(false)
  const [chosen, setChosen] = useState<RoadMode | null>(null)
  const [mapPoint, setMapPoint] = useState<{ lat: number; lon: number } | null>(null)
  const [inspectSearchPin, setInspectSearchPin] = useState<Place | null>(null)
  const [film, setFilm] = useState<Itinerary | null>(null)
  const opener = useRef<HTMLButtonElement>(null)
  const roads = useRef<Map<string, Road | null>>(new Map()) // null: asked, and no road came back
  const { onSelect, itinerary, places } = props
  const stay = stayOf(itinerary, places)
  const [stayPin] = useState(() => Object.assign(document.createElement('button'), { type: 'button', className: 'trip-pin trip-pin--stay' }))
  const filming = film != null && film === itinerary // another itinerary ends the one playing
  const planned = plannedMode(itinerary)
  const mode = chosen ?? planned
  const legs = useMemo(() => journeyLegs(itinerary, places, mode), [itinerary, places, mode])
  const stops = useMemo(() => itinerary ? tourStops(itinerary).filter(({ day, stop }) => places[itinerary.days[day].stops[stop].place_id]) : [], [itinerary, places])
  const viewing = props.viewing && !filming && itinerary != null && stops.length > 0
  const viewDay = useRef(0) // the day last looked at stays on screen when no stop is chosen
  if (props.selected && props.selected !== 'stay') viewDay.current = props.selected.day
  const day = stops.some((item) => item.day === viewDay.current) ? viewDay.current : stops[0]?.day ?? 0
  const latest = useRef({ center: props.center, onSelect, legs, filming, viewing })
  latest.current = { center: props.center, onSelect, legs, filming, viewing }

  function fit() {
    const pts = [...props.itinerary?.days.flatMap(d => d.stops).map(s => props.places[s.place_id]) ?? [], stay].filter((p) => p !== undefined)
    if (!map.current || !pts.length) return
    const bounds = new goongjs.LngLatBounds(); pts.forEach(p => bounds.extend([p.lon, p.lat]))
    // A road can swing well outside the stops it joins.
    latest.current.legs.forEach(({ key }) => roads.current.get(key)?.coordinates.forEach((point) => bounds.extend(point)))
    // Hidden behind another tab the map has no size, and fitting it then would throw.
    if (!container.current?.clientWidth) return
    map.current.fitBounds(bounds, { padding: { top: 56, bottom: 190, left: 40, right: 40 }, maxZoom: 15, duration: duration(1000) })
  }
  const refit = useRef(fit)
  refit.current = fit
  useEffect(() => {
    if (key === null) return
    if (!key) { setError(t('tripChat.goongApiKeyMissing')); return }
    const unavailable = locale === 'en' ? 'Map unavailable. Chat and the itinerary still work.'
      : 'Không mở được bản đồ. Bạn vẫn có thể trò chuyện và xem lịch trình.'
    if (!goongjs.supported()) { setError(unavailable); return }
    let disposed = false
    goongjs.accessToken = key
    // The constructor can throw synchronously before Goong registers error events.
    let m: InstanceType<typeof goongjs.Map>
    try {
      m = new goongjs.Map({ container: container.current!, style: GOONG_STYLES[getTheme() === 'dark' ? 'dark' : 'streets'],
        center: latest.current.center, zoom: 12.5, pitch: 45, attributionControl: true })
    } catch {
      container.current?.replaceChildren()
      setError(unavailable)
      return
    }
    map.current = m
    const removeMissingImageFallback = installMissingStyleImageFallback(m)
    // Goong must track layout changes as well as browser window resizes.
    let hidden = false
    const resizeObserver = new ResizeObserver(([entry]) => {
      m.resize()
      if (hidden && entry.contentRect.width && !latest.current.viewing) refit.current()
      hidden = !entry.contentRect.width
    })
    resizeObserver.observe(container.current!)
    m.on('load', () => {
      if (disposed) return
      setReady(true)
    })
    m.on('click', (event: any) => {
      if (latest.current.filming || latest.current.viewing) return
      setInspectSearchPin(null)
      latest.current.onSelect(null)
      setMapPoint({ lat: event.lngLat.lat, lon: event.lngLat.lng })
    })
    m.on('error', () => setError(t('tripChat.mapLoadError')))
    return () => { disposed = true; resizeObserver.disconnect(); removeMissingImageFallback(); m.remove(); map.current = null }
  }, [key, t])

  useEffect(() => {
    if (!ready) return
    const m = map.current
    const markers: any[] = []
    itinerary?.days.forEach((d, day) => {
      d.stops.forEach((s, index) => {
        const p = places[s.place_id]; if (!p) return
        const el = document.createElement('button'); el.type = 'button'; el.className = 'trip-pin'; el.dataset.stop = `${day}.${index}`
        el.textContent = `${day + 1}.${index + 1}`; el.style.backgroundColor = COLORS[day % COLORS.length]; el.title = p.name
        el.addEventListener('click', event => { event.stopPropagation(); if (latest.current.filming) return; setMapPoint(null); setInspectSearchPin(null); latest.current.onSelect({ day, stop: index }) })
        markers.push(new goongjs.Marker(el).setLngLat([p.lon, p.lat]).addTo(m))
      })
    })
    if (stay) {
      stayPin.dataset.stop = 'stay'
      stayPin.title = `${kindName(stay.kind, locale)}: ${stay.name}`
      stayPin.setAttribute('aria-label', stayPin.title)
      stayPin.onclick = (event) => { event.stopPropagation(); if (latest.current.filming) return; setMapPoint(null); setInspectSearchPin(null); latest.current.onSelect('stay') }
      markers.push(new goongjs.Marker(stayPin).setLngLat([stay.lon, stay.lat]).addTo(m))
    }
    props.searchPins.forEach(p => {
      const el = document.createElement('button'); el.type = 'button'; el.className = 'trip-pin trip-pin--searching';
      el.textContent = p.rank_position == null ? '' : String(p.rank_position)
      el.title = p.rank_position == null
        ? p.name
        : `${p.name}, ${t('tripChat.rankPosition', { rank: p.rank_position, total: p.rank_candidate_count ?? '?' })}`
      el.setAttribute('aria-label', locale === 'en' ? `View ${el.title}` : `Xem thông tin ${el.title}`)
      el.addEventListener('click', event => { event.stopPropagation(); if (latest.current.filming) return; setMapPoint(null); setInspectSearchPin(p); latest.current.onSelect(null) })
      markers.push(new goongjs.Marker(el).setLngLat([p.lon, p.lat]).addTo(m))
    })
    if (latest.current.viewing) { /* the plan view moves the map itself */ }
    else if (itinerary) fit()
    else m.flyTo({ center: props.center, zoom: 12.5, duration: duration(1000) })
    return () => markers.forEach(marker => marker.remove())
  }, [ready, props.itinerary, props.places, props.searchPins, props.center, t, locale])

  useEffect(() => {
    if (!ready || !map.current) return
    const m = map.current
    const controller = new AbortController()
    const known = roads.current
    const missing = [...new Map(legs.filter(({ key }) => !known.get(key)).map((leg) => [leg.key, leg])).values()]
    missing.forEach(({ key }) => known.delete(key))
    const draw = () => {
      const data = { type: 'FeatureCollection', features: legs.map(({ key, day, from, to }, leg) => {
        const road = known.get(key)
        // A leg without a road is joined by a straight dashed line, so the order of the stops still reads.
        return { type: 'Feature', properties: { color: COLORS[day % COLORS.length], road: Boolean(road), leg, day },
          geometry: { type: 'LineString', coordinates: road?.coordinates ?? [[from.lon, from.lat], [to.lon, to.lat]] } }
      }) }
      if (m.getSource('trip-routes')) m.getSource('trip-routes').setData(data)
      else {
        m.addSource('trip-routes', { type: 'geojson', data })
        for (const road of [true, false]) m.addLayer({ id: `trip-routes-${road ? 'road' : 'straight'}`, type: 'line', source: 'trip-routes', filter: ['==', 'road', road],
          layout: { 'line-join': 'round', 'line-cap': road ? 'round' : 'butt' },
          paint: { 'line-color': ['get', 'color'], 'line-width': road ? 4 : 3, 'line-opacity': 0.85, ...(road ? {} : { 'line-dasharray': [2, 1.6] }) } })
      }
    }
    draw()
    setWaiting(missing.length)
    setBlocked(false)
    let refused = false
    const worker = async () => {
      for (let leg = missing.shift(); leg; leg = missing.shift()) {
        try {
          if (refused) throw new Error('No more roads for now')
          const { data } = await api.get<Road>('/trips/road', { params: { origin: leg.from.id, destination: leg.to.id, mode: leg.mode }, signal: controller.signal })
          known.set(leg.key, data)
        } catch (failure) {
          if (controller.signal.aborted) return
          // One place without a road says nothing about the others. A spent quota or a missing key does.
          const code = axios.isAxiosError(failure) ? failure.response?.data?.detail?.code : null
          if (axios.isAxiosError(failure) && failure.response?.status === 429 || ['ROUTING_QUOTA_EXCEEDED', 'ROUTING_ACCESS_DENIED', 'ROUTING_NOT_CONFIGURED'].includes(code)) {
            refused = true
            setBlocked(true)
          }
          known.set(leg.key, null)
        }
        if (controller.signal.aborted) return
        draw()
        setWaiting((count) => count - 1)
      }
    }
    void Promise.all([worker(), worker(), worker()])
    return () => controller.abort()
  }, [ready, legs])

  // The plan view shows one day and the stay, with the chosen one lit. The film marks its own pins and roads.
  useEffect(() => {
    if (!ready || filming) return
    const chosen = !viewing || !props.selected ? '' : props.selected === 'stay' ? 'stay' : `${props.selected.day}.${props.selected.stop}`
    stage.current!.querySelectorAll<HTMLElement>('.trip-pin').forEach((pin) => {
      pin.toggleAttribute('data-now', pin.dataset.stop === chosen)
      pin.toggleAttribute('data-off', viewing && pin.dataset.stop !== 'stay' && !pin.dataset.stop?.startsWith(`${day}.`))
    })
    for (const id of ['trip-routes-road', 'trip-routes-straight']) if (map.current.getLayer(id)) map.current.setPaintProperty(id, 'line-opacity', viewing ? ['case', ['==', ['get', 'day'], day], .9, 0] : .85)
  }, [ready, itinerary, places, props.searchPins, props.selected, viewing, filming, day, t, locale])

  const selectedId = selectedPlace(props.itinerary, props.selected)
  const selected = selectedId == null ? undefined : props.places[selectedId]
  const popupPlace = inspectSearchPin ?? selected

  useEffect(() => {
    if (props.selected != null) { setMapPoint(null); setInspectSearchPin(null) }
  }, [props.selected])
  useEffect(() => {
    if (inspectSearchPin && !props.searchPins.some(place => place.id === inspectSearchPin.id)) setInspectSearchPin(null)
  }, [props.searchPins, inspectSearchPin])
  useEffect(() => {
    // flyTo drops the offset when it does not animate, easeTo keeps it.
    if (!ready || !selected || viewing || filming) return
    map.current.resize()
    map.current[duration(1) ? 'flyTo' : 'easeTo']({ center: [selected.lon, selected.lat], zoom: 16, pitch: 60, duration: duration(1800),
      offset: [0, -map.current.getContainer().clientHeight / 4] }) // the card about the place covers the lower half
  }, [ready, selected, viewing, filming])

  // Once the roads are in, and once the journey is over, the whole itinerary is in view again.
  useEffect(() => {
    if (!ready || waiting || filming || viewing || props.selected) return
    map.current.resize()
    map.current.jumpTo({ pitch: 45, bearing: 0 })
    fit()
  }, [ready, waiting, filming, viewing])
  const play = () => { setMapPoint(null); setInspectSearchPin(null); if (!viewing) onSelect(null); setFilm(itinerary) }
  const endFilm = () => { setFilm(null); requestAnimationFrame(() => opener.current?.focus()) } // gone while the plan view is open

  const known = legs.map(({ key }) => roads.current.get(key))
  const lost = known.filter((road) => road === null).length
  const total = journeyTotal(legs, roads.current)
  const credits = [...new Set(known.flatMap((road) => road?.credit || []))]
  const vehicle = (id: RoadMode) => VEHICLES.find((item) => item.id === id)!
  const notes = [
    lost > 0 && (blocked ? (en ? 'The road service takes no more requests for now.' : 'Dịch vụ chỉ đường tạm thời không nhận thêm lượt tra.') : ''),
    lost > 0 && (en ? `${lost} of ${legs.length} legs have no road yet. Dashed lines only join two places.` : `${lost} trong ${legs.length} chặng chưa có đường đi. Nét đứt chỉ nối thẳng hai chỗ.`),
    known.some((road) => road?.by_vehicle) && (en ? 'Walks are measured along the motorbike road, so the real walk may be shorter.' : 'Chặng đi bộ đang đo theo đường xe máy, đi thật có thể ngắn hơn.'),
    mode !== planned && (en ? `The times in the itinerary are still for ${vehicle(planned).en.toLowerCase()}.` : `Giờ trong lịch vẫn xếp theo ${vehicle(planned).vi.toLowerCase()}.`),
  ].filter(Boolean)

  return <dialog ref={stage} open className="trip-stage" data-mode={filming ? 'film' : viewing ? 'view' : undefined} aria-label={filming ? t('tripChat.startTour') : viewing ? (en ? 'Itinerary' : 'Xem lịch') : en ? 'Map' : 'Bản đồ'}
    onKeyDown={(event) => { if (event.key === 'Escape' && (filming || viewing)) event.stopPropagation() }}>{/* it closes the dialog and leaves the chosen stop alone */}
    <div ref={container} className="trip-map-surface" />
    {stay && createPortal(<BedDouble size={19} aria-hidden="true" />, stayPin)}
    {error && !ready && <p role="status" className="trip-offline">{error}</p>}
    {error && ready && <p role="status" className="trip-map-notice">{error}</p>}
    {filming ? <JourneyFilm map={map} stage={stage} itinerary={film} places={places} legs={legs} roads={roads.current} colors={COLORS} onClose={endFilm} /> : viewing ? <PlanView map={map} ready={ready} stage={stage} itinerary={itinerary} places={places} stops={stops} day={day} selected={props.selected} onSelect={onSelect}
      acts={props.acts} onPlay={ready && !waiting ? play : undefined} onClose={() => props.onView(false)} /> : <div className="trip-dock">
      {(popupPlace || mapPoint) && <aside className="trip-place-popup">
        <button aria-label={t('tripChat.closePlaceInfo')} onClick={() => { setMapPoint(null); setInspectSearchPin(null); props.onSelect(null) }}><X size={18} aria-hidden="true" /></button>
        {popupPlace ? <PlacePopup place={popupPlace} date={props.selected && props.selected !== 'stay' ? props.itinerary?.days[props.selected.day]?.date ?? null : null}
          pinned={!inspectSearchPin && props.pins.includes(popupPlace.id)} /> : (
            <div className="grid max-h-[70vh] w-[min(22rem,calc(100vw-2rem))] gap-2 overflow-y-auto bg-[var(--bg-surface)] p-3 text-[var(--text-main)]">
              <h3 className="text-sm font-bold">{t('tripChat.pointConditions')}</h3>
              <p className="text-xs text-[var(--text-muted)]">{mapPoint!.lat.toFixed(5)}, {mapPoint!.lon.toFixed(5)}</p>
              <LocationConditions latitude={mapPoint!.lat} longitude={mapPoint!.lon} />
            </div>
        )}
      </aside>}
      {ready && legs.length > 0 && <div className="journey" role="group" aria-label={t('tripChat.startTour')}>
        <div className="journey-now">
          <p><b>{total ? roadText(total.metres, total.seconds, locale) : waiting > 0 ? (en ? 'Measuring the roads' : 'Đang đo đường đi') : (en ? 'Total not known yet' : 'Chưa đủ đường để cộng')}</b><span>{en ? 'Whole itinerary, along real roads' : 'Cả lịch, tính theo đường thật'}</span></p>
          <div><button type="button" className="btn-line" data-watch onClick={() => props.onView(true)}><GalleryVerticalEnd size={17} aria-hidden="true" />{en ? 'View plan' : 'Xem lịch'}</button>
          {stops.length > 1 && <button ref={opener} type="button" className="btn-line" disabled={waiting > 0} onClick={play}><Play size={17} aria-hidden="true" />{t('tripChat.startTour')}</button>}</div>
        </div>
        <div className="journey-by" role="group" aria-label={en ? 'Travel by' : 'Phương tiện'}>
          {VEHICLES.map(({ id, Icon, ...label }) => <button key={id} type="button" aria-pressed={mode === id} onClick={() => setChosen(id)}><Icon size={18} aria-hidden="true" />{label[locale]}</button>)}
        </div>
        <small>
          {notes.map((note) => <span key={String(note)}>{note} </span>)}
          {credits.map((credit) => <a key={credit} href={credit.startsWith('Goong') ? GOONG_CREDIT : OSM_CREDIT} target="_blank" rel="noopener noreferrer">{credit}</a>)}{' '}
          <a href="/cinema/credits.html#xe" target="_blank" rel="noopener noreferrer">{en ? '3D models' : 'Mô hình 3D'}</a>
        </small>
      </div>}
    </div>}
  </dialog>
}
