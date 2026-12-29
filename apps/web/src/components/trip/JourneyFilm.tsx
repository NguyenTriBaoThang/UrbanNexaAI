import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { createPortal } from 'react-dom'
import { ChevronLeft, ChevronRight, Pause, Play, RotateCcw, X } from 'lucide-react'
import goongjs from '@goongmaps/goong-js'
import type { Itinerary, Place } from '../../api/trips'
import { useTranslation } from '../../i18n'
import { clockText, eased, pathOf, playMs, roadText, skyAt, stay, trip, turn, type JourneyLeg, type Road } from './journey'
import { tourStops } from './place'
import PlaceCard, { photosOf } from './PlaceCard'
import { VEHICLES } from './vehicles'
import type { Vehicle } from './vehicle3d'

const DWELL_MS = 5200
const QUIET_MS = 1800
const HIDDEN_LABELS = /^(poi-(?!tree)|place-(village|neighbourhood|town|suburb))/
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches
const line = (coordinates: [number, number][]) => ({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates } })

/** At stop `at`, or on the way to it. */
type Scene = { at: number; moving: boolean; paused: boolean }
type Props = {
  map: RefObject<any>; stage: RefObject<HTMLDialogElement | null>; itinerary: Itinerary; places: Record<string, Place>
  legs: JourneyLeg[]; roads: ReadonlyMap<string, Road | null>; colors: string[]; onClose(): void
}

/** The itinerary played over the whole screen: a vehicle on the real road, the clock, and the place one is going to. */
export default function JourneyFilm({ map, stage, itinerary, places, legs, roads, colors, onClose }: Props) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const [stops] = useState(() => tourStops(itinerary).filter(({ day, stop }) => places[itinerary.days[day].stops[stop].place_id])
    .map(({ day, stop }) => ({ day, stop, visit: itinerary.days[day].stops[stop], place: places[itinerary.days[day].stops[stop].place_id] })))
  const [scene, setScene] = useState<Scene>({ at: 0, moving: true, paused: false })
  const last = scene.at === stops.length - 1 && !scene.moving
  const run = useRef(0)
  const progress = useRef(0) // of the scene, kept over a pause
  const clock = useRef<HTMLTimeElement>(null)
  const sky = useRef<HTMLDivElement>(null)
  const track = useRef<HTMLSpanElement>(null)
  const main = useRef<HTMLButtonElement>(null)
  const vehicle = useRef<Vehicle | null>(null)
  const offRoad = useRef<(() => void) | null>(null) // takes the vehicle off the map
  const [riderElement] = useState(() => Object.assign(document.createElement('div'), { className: 'trip-rider' }))
  const close = useRef(onClose)
  close.current = onClose

  const legTo = (at: number) => {
    const [a, b] = [stops[at - 1], stops[at]]
    return a && a.day === b?.day ? legs.find((leg) => leg.day === a.day && leg.from.id === a.place.id && leg.to.id === b.place.id) : undefined
  }
  const setClock = (minutes: number) => {
    if (clock.current) clock.current.textContent = clockText(minutes)
    if (sky.current) sky.current.style.backgroundColor = skyAt(minutes)
  }
  /** Where the action sits on the screen: clear of the clock above and of the card, which is beside it or below it. */
  const offset = (): [number, number] => {
    const { clientWidth, clientHeight } = map.current.getContainer()
    return clientWidth >= 900 ? [-150, clientHeight * .1] : [0, -clientHeight * .21]
  }
  const travelled = (at: number, now: [number, number][] = []) => {
    const day = stops[at].day
    const before = stops.flatMap((item, i) => i > 0 && i < at && item.day === day ? [roads.get(legTo(i)?.key ?? '')?.coordinates ?? []] : [])
    map.current.getSource('journey')?.setData({ type: 'FeatureCollection', features: [...before, now].filter((part) => part.length > 1).map(line) })
  }

  /** Runs `step` from where the scene stands to its end. False when something else took over. */
  function play(ms: number, id: number, step: (done: number, seconds: number) => void): Promise<boolean> {
    return new Promise((finish) => {
      let before = performance.now()
      const frame = (now: number) => {
        if (run.current !== id || !map.current) return finish(false)
        const passed = Math.min(64, Math.max(0, now - before)) // a tab in the background does not skip the road
        before = now
        progress.current = Math.min(1, progress.current + passed / ms)
        step(progress.current, passed / 1000)
        if (progress.current < 1) requestAnimationFrame(frame)
        else finish(true)
      }
      requestAnimationFrame(frame)
    })
  }

  async function drive(at: number, id: number): Promise<boolean> {
    const m = map.current
    const { visit, place } = stops[at]
    const leg = legTo(at)
    const road = leg && roads.get(leg.key)
    const [arrive] = stay(visit)
    // Nothing drives along a line that is not a road, nor for a visitor who asked for less motion.
    if (!leg || !road || road.coordinates.length < 2 || still()) {
      travelled(at)
      setClock(arrive)
      if (still()) return true
      m.flyTo({ center: [place.lon, place.lat], zoom: 16.2, pitch: 58, bearing: at % 2 ? 24 : -20, offset: offset(), duration: 2600 })
      return play(2600, id, () => {})
    }
    const path = pathOf(road.coordinates)
    const [from, to] = trip(stops[at - 1].visit, visit, road.duration_sec)
    const ms = playMs(road.duration_sec)
    // Close enough to see the houses stand up, unless the road is so long that it would rush past.
    const zoom = Math.min(16.5, Math.max(14, Math.log2(78271.5 * Math.cos(place.lat * Math.PI / 180) * 460 * (ms / 1000) / road.distance_m)))
    // From behind and a little to the side, where one can tell what is driving.
    const ahead = (done: number) => path(Math.min(1, eased(done) + .06)).heading - 32
    const marker = new goongjs.Marker(riderElement)
    let bearing = m.getBearing(), start = path(eased(progress.current)), seconds = 0
    const pose = () => {
      const ready = vehicle.current?.has(leg.mode)
      riderElement.toggleAttribute('data-model', Boolean(ready))
      riderElement.toggleAttribute('data-west', Math.sin((start.heading - m.getBearing()) * Math.PI / 180) < 0)
      if (ready) vehicle.current!.draw(leg.mode, start.heading, m.getBearing(), m.getPitch(), seconds)
      seconds = 0
    }
    marker.setLngLat(start.at).addTo(m)
    m.on('move', pose)
    offRoad.current = () => { m.off('move', pose); marker.remove(); offRoad.current = null }
    setClock(from + (to - from) * eased(progress.current))
    travelled(at, start.done)
    bearing += turn(bearing, ahead(progress.current))
    pose()
    m.easeTo({ center: start.at, zoom, pitch: 60, bearing, offset: offset(), duration: 1100 })
    const waited = performance.now()
    while (performance.now() - waited < 1100) {
      await new Promise(requestAnimationFrame)
      if (run.current !== id || !map.current) return false
    }
    const arrived = await play(ms, id, (done, passed) => {
      start = path(eased(done))
      seconds = passed
      bearing += turn(bearing, ahead(done)) * (1 - Math.exp(-passed * 1.6)) // turns with the road, without jerks
      setClock(from + (to - from) * eased(done))
      travelled(at, start.done)
      const fill = track.current?.querySelector<HTMLElement>('[data-now]')
      if (fill) fill.style.transform = `scaleX(${eased(done)})`
      marker.setLngLat(start.at)
      m.easeTo({ center: start.at, zoom, pitch: 60, bearing, offset: offset(), duration: 0 })
    })
    if (arrived) offRoad.current?.() // paused, the vehicle waits on the road
    return arrived
  }

  async function dwell(at: number, id: number): Promise<boolean> {
    const m = map.current
    const { visit, place } = stops[at]
    const [from, to] = stay(visit) // free time before the next stop is skipped
    const own = legTo(at)
    travelled(at, roads.get(own?.key ?? '')?.coordinates)
    setClock(from)
    if (still()) {
      m.easeTo({ center: [place.lon, place.lat], zoom: 16.2, pitch: 45, bearing: 0, offset: offset(), duration: 0 })
      return play(DWELL_MS, id, () => {})
    }
    if (progress.current === 0) m.easeTo({ center: [place.lon, place.lat], zoom: 16.4, pitch: 58, bearing: m.getBearing() + (at % 2 ? -14 : 14), offset: offset(), duration: DWELL_MS, easing: (t: number) => 1 - (1 - t) ** 3 })
    return play(DWELL_MS, id, (done) => setClock(from + (to - from) * done))
  }

  const halt = () => { run.current++; offRoad.current?.() }
  async function go(at: number, moving: boolean) {
    halt()
    const id = run.current
    for (; ; at++, moving = true) {
      if (moving) {
        setScene({ at, moving, paused: false })
        if (!await drive(at, id)) return
        progress.current = 0
      }
      setScene({ at, moving: false, paused: false })
      if (!await dwell(at, id)) return
      progress.current = 0
      if (at === stops.length - 1) return setScene({ at, moving: false, paused: true })
    }
  }
  const pause = () => {
    if (!map.current) return
    run.current++
    map.current.stop()
    setScene((now) => ({ ...now, paused: true }))
  }
  const jump = (at: number) => {
    if (at < 0 || at >= stops.length) return
    progress.current = 0
    const { paused } = scene, { place } = stops[at]
    map.current?.easeTo({ center: [place.lon, place.lat], zoom: 16.4, offset: offset(), duration: 0 }) // a cut, not a flight across the city
    void go(at, false)
    if (!paused || last) return
    // A paused film stays paused on the stop one jumps to.
    run.current++
    setScene({ at, moving: false, paused: true })
  }
  const toggle = () => {
    if (!scene.paused) return pause()
    if (!last) return void go(scene.at, scene.moving)
    progress.current = 0
    void go(0, true)
  }
  const act = useRef({ toggle, pause })
  act.current = { toggle, pause }

  // The browser's own modal dialog: above the whole page, the rest of it out of reach, Escape closes.
  useLayoutEffect(() => {
    const dialog = stage.current!
    dialog.close()
    dialog.showModal()
    main.current?.focus({ preventScroll: true })
    const closed = () => { if (!dialog.matches(':modal')) close.current() }
    dialog.addEventListener('close', closed)
    return () => { dialog.removeEventListener('close', closed); dialog.close(); dialog.open = true }
  }, [stage])

  useEffect(() => {
    const m = map.current
    m.resize()
    const labels: string[] = m.getStyle().layers.filter((layer: any) => layer.type === 'symbol' && HIDDEN_LABELS.test(layer.id) && layer.layout?.visibility !== 'none').map((layer: any) => layer.id)
    labels.forEach((id) => m.setLayoutProperty(id, 'visibility', 'none'))
    m.addSource('journey', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
    const layout = { 'line-cap': 'round', 'line-join': 'round' }
    m.addLayer({ id: 'journey-glow', type: 'line', source: 'journey', layout, paint: { 'line-width': 20, 'line-blur': 14, 'line-opacity': .5 } })
    m.addLayer({ id: 'journey-edge', type: 'line', source: 'journey', layout, paint: { 'line-color': '#fbfcfd', 'line-width': 10 } })
    m.addLayer({ id: 'journey-line', type: 'line', source: 'journey', layout, paint: { 'line-width': 6 } })
    const click = () => act.current.toggle()
    const drag = () => act.current.pause()
    m.on('click', click)
    m.on('dragstart', drag)
    const modes = [...new Set(legs.map((leg) => leg.mode))]
    let gone = false
    if (!still()) void import('./vehicle3d').then(({ createVehicle }) => {
      if (gone) return
      vehicle.current = createVehicle()
      riderElement.append(vehicle.current.canvas)
      return Promise.all(modes.map(vehicle.current.load))
    }).catch(() => { /* the icon in the marker drives instead */ })
    void go(0, true)
    return () => {
      gone = true
      halt()
      vehicle.current?.dispose()
      vehicle.current?.canvas.remove()
      vehicle.current = null
      if (!map.current) return
      m.off('click', click)
      m.off('dragstart', drag)
      m.stop()
      for (const id of ['journey-line', 'journey-edge', 'journey-glow']) m.removeLayer(id)
      m.removeSource('journey')
      labels.forEach((id) => m.setLayoutProperty(id, 'visibility', 'visible'))
    }
  }, []) // one film from opening to closing

  const { day, stop, visit, place } = stops[scene.at]
  const leg = scene.moving ? legTo(scene.at) : undefined
  useEffect(() => {
    const m = map.current
    const color = colors[day % colors.length]
    for (const id of ['journey-line', 'journey-glow']) m.setPaintProperty(id, 'line-color', color)
    // Of the drawn itinerary only the road being driven stays, faintly, to show where it goes.
    const active = leg ? legs.indexOf(leg) : -1
    for (const id of ['trip-routes-road', 'trip-routes-straight']) if (m.getLayer(id)) m.setPaintProperty(id, 'line-opacity', ['case', ['==', ['get', 'leg'], active], .4, 0])
    stage.current?.querySelectorAll<HTMLElement>('.trip-pin').forEach((pin) => pin.toggleAttribute('data-now', pin.dataset.stop === `${day}.${stop}`))
    return () => {
      if (!map.current) return
      for (const id of ['trip-routes-road', 'trip-routes-straight']) if (m.getLayer(id)) m.setPaintProperty(id, 'line-opacity', .85)
    }
  }, [scene.at, scene.moving])

  // On the road everything but the clock and the place steps aside, until the pointer or the keyboard is used.
  const quiet = scene.moving && !scene.paused
  useEffect(() => {
    const dialog = stage.current!
    let timer = 0
    const wake = () => {
      clearTimeout(timer)
      dialog.removeAttribute('data-quiet')
      if (quiet) timer = window.setTimeout(() => dialog.setAttribute('data-quiet', ''), QUIET_MS)
    }
    const events = ['pointermove', 'pointerdown', 'keydown'] as const
    wake()
    events.forEach((name) => dialog.addEventListener(name, wake))
    return () => { clearTimeout(timer); dialog.removeAttribute('data-quiet'); events.forEach((name) => dialog.removeEventListener(name, wake)) }
  }, [quiet, stage])

  useEffect(() => { // the photos of the next stop, before one leaves for it
    const next = stops[scene.at + 1]
    if (next) photosOf(next.place).forEach(({ url }) => { Object.assign(new Image(), { referrerPolicy: 'no-referrer', src: url }) })
  }, [scene.at, stops])

  const keys = useRef((_event: KeyboardEvent) => {})
  keys.current = (event) => {
    if (event.key === 'ArrowRight') jump(scene.at + 1)
    else if (event.key === 'ArrowLeft') jump(scene.at - 1)
    else if (event.key === ' ' && !(event.target as HTMLElement).closest('button, a')) toggle()
    else return
    event.preventDefault()
    event.stopPropagation() // the map moves with the arrows too
  }
  useEffect(() => {
    const dialog = stage.current!
    const press = (event: KeyboardEvent) => keys.current(event)
    dialog.addEventListener('keydown', press, true)
    return () => dialog.removeEventListener('keydown', press, true)
  }, [stage])

  const road = leg && roads.get(leg.key)
  const by = leg && VEHICLES.find(({ id }) => id === leg.mode)!
  const Icon = by?.Icon
  const several = itinerary.days.length > 1
  const today = stops.map((item, at) => ({ ...item, at })).filter((item) => item.day === day)
  const label = road ? `${by![locale]} ${roadText(road.distance_m, road.duration_sec, locale)}`
    : leg ? (en ? 'No road found for this leg' : 'Chưa lấy được đường đi của chặng này')
      : `${several ? `${en ? 'Day' : 'Ngày'} ${day + 1}, ` : ''}${en ? `stop ${stop + 1} of ${today.length}` : `điểm ${stop + 1} trong ${today.length}`}`

  return <>
    <div ref={sky} className="film-sky" aria-hidden="true" />
    <div className="film-clock">
      <time ref={clock} />{/* written by setClock, sixty times a second */}
      <p>{label.charAt(0).toUpperCase() + label.slice(1)}</p>
    </div>
    <div className="film-card" aria-live="polite">
      <PlaceCard key={scene.at} place={place} date={itinerary.days[day].date} why={visit.reason} top={
        <p className="film-when"><b>{clockText(stay(visit)[0])} {en ? 'to' : 'đến'} {clockText(stay(visit)[1])}</b><span>{scene.moving ? (en ? 'On the way' : 'Đang tới') : (en ? 'You are here' : 'Đang ở đây')}</span></p>} />
    </div>
    <div className="film-bar" role="group" aria-label={en ? 'Playback' : 'Điều khiển hành trình'}>
      <button type="button" aria-label={en ? 'Previous stop' : 'Điểm trước'} disabled={scene.at === 0} onClick={() => jump(scene.at - 1)}><ChevronLeft size={21} aria-hidden="true" /></button>
      <button ref={main} type="button" className="film-play" aria-label={!scene.paused ? (en ? 'Pause' : 'Tạm dừng') : last ? (en ? 'Play again' : 'Chạy lại từ đầu') : (en ? 'Continue' : 'Chạy tiếp')} onClick={toggle}>
        {!scene.paused ? <Pause size={20} aria-hidden="true" /> : last ? <RotateCcw size={20} aria-hidden="true" /> : <Play size={20} aria-hidden="true" />}</button>
      <button type="button" aria-label={en ? 'Next stop' : 'Điểm sau'} disabled={scene.at === stops.length - 1} onClick={() => jump(scene.at + 1)}><ChevronRight size={21} aria-hidden="true" /></button>
      <span ref={track} className="film-track">
        {today.map((item, i) => <span key={item.at}>
          {i > 0 && <i aria-hidden="true"><i key={String(scene.at)} data-now={item.at === scene.at && scene.moving ? '' : undefined} style={{ transform: `scaleX(${item.at < scene.at || item.at === scene.at && !scene.moving ? 1 : 0})` }} /></i>}
          <button type="button" aria-current={item.at === scene.at ? 'step' : undefined} data-past={item.at < scene.at || undefined} aria-label={`${item.visit.start_time}, ${item.place.name}`} onClick={() => jump(item.at)}>{item.visit.start_time}</button>
        </span>)}
      </span>
      <button type="button" aria-label={en ? 'Close the journey' : 'Đóng phần xem hành trình'} onClick={onClose}><X size={20} aria-hidden="true" /></button>
    </div>
    {Icon && createPortal(<Icon size={22} aria-hidden="true" />, riderElement)}
  </>
}
