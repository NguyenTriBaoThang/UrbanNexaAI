import { getTheme } from '../../theme'
import { GOONG_STYLES } from '../map/GoongTileLayer'
import { api, getRoutingCapabilities } from '../../api/client'
import { roadCoordinates, roadSegments, routeRequest } from './roadRoutes'
import type { RouteResult } from '../../types/routing'
import { GOONG_MAPTILES_KEY } from '../map/goongConfig'
import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import goongjs from '@goongmaps/goong-js'
import '@goongmaps/goong-js/dist/goong-js.css'
import type { Itinerary, Place } from '../../api/trips'
import { selectedPlace, tourStops, type Selected } from './place'
import PlacePopup from './PlacePopup'
import LocationConditions from './LocationConditions'
import { DEFAULT_CALIBRATIONS, sanitizeCalibration } from '../3d/landmark/types'
import { createLandmarkLayer } from './landmarkLayer'
import { installMissingStyleImageFallback } from '../map/missingStyleImages'
import { useTranslation } from '../../i18n'
import DayTransfers from './DayTransfers'

// Một màu cho mỗi ngày, đọc được trên nền bản đồ sáng; số trên biển cũng ghi ngày.
const COLORS = ['#2a639c', '#a5512e', '#2c7a55', '#a2455f', '#12707f', '#83548e']
const duration = (ms: number) => matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : ms
type Props = { travelMode?: string; center: [number, number]; searchPins: Place[]; itinerary: Itinerary | null; places: Record<string, Place>; selected: Selected; onSelect(s: Selected): void; padding: { left: number; right: number }; pins: number[]; onPin?(id: number, pinned: boolean): void }

export default function TripMap(props: Props) {
  const { t, locale } = useTranslation()
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<any>(null)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [roadStatus, setRoadStatus] = useState('')
  const [roadCredit, setRoadCredit] = useState('')
  const [walkingVersion, setWalkingVersion] = useState<string | null>()
  const [walkingShown, setWalkingShown] = useState(false)

  useEffect(() => {
    let active = true
    void getRoutingCapabilities().then(caps => {
      if (active) setWalkingVersion(caps.supported_modes.includes('walking') ? caps.walking_network_version ?? null : null)
    }).catch(() => { if (active) setWalkingVersion(null) })
    return () => { active = false }
  }, [])
  const [mapPoint, setMapPoint] = useState<{ lat: number; lon: number } | null>(null)
  const [inspectSearchPin, setInspectSearchPin] = useState<Place | null>(null)
  const [tour, setTour] = useState<number | null>(null)
  const run = useRef(0)
  const roadCache = useRef<Map<string, { at: number; coordinates: number[][]; credit: string }>>(new Map())
  const { padding, onSelect, travelMode } = props
  const stop = () => { run.current++; setTour(null) }
  const latest = useRef({ center: props.center, onSelect })
  latest.current = { center: props.center, onSelect }

  function fit() {
    const pts = props.itinerary?.days.flatMap(d => d.stops).map(s => props.places[s.place_id]).filter(Boolean) ?? []
    if (!map.current || !pts.length) return
    const bounds = new goongjs.LngLatBounds(); pts.forEach(p => bounds.extend([p.lon, p.lat]))
    const width = container.current?.clientWidth ?? 1000
    const pad = width < 1100 ? { left: 80, right: 24 } : padding
    map.current.fitBounds(bounds, { padding: { top: 80, bottom: 100, ...pad }, maxZoom: 15, duration: duration(1000) })
  }
  useEffect(() => {
    const key = GOONG_MAPTILES_KEY
    if (!key) { setError(t('tripChat.goongApiKeyMissing')); return }
    let disposed = false
    goongjs.accessToken = key
    // The constructor can throw synchronously before Goong registers error events.
    let m: InstanceType<typeof goongjs.Map>
    try {
      m = new goongjs.Map({ container: container.current!, style: GOONG_STYLES[getTheme() === 'dark' ? 'dark' : 'streets'],
        center: latest.current.center, zoom: 12.5, pitch: 45, attributionControl: true })
    } catch {
      container.current?.replaceChildren()
      setError(locale === 'en' ? 'Map unavailable. Chat and the itinerary still work.'
        : 'Không mở được bản đồ. Bạn vẫn có thể trò chuyện và xem lịch trình.')
      return
    }
    map.current = m
    const removeMissingImageFallback = installMissingStyleImageFallback(m)
    // Goong must track layout changes as well as browser window resizes.
    const resizeObserver = new ResizeObserver(() => m.resize())
    resizeObserver.observe(container.current!)
    m.on('load', () => {
      if (disposed) return
      setReady(true)
      const defaults = Object.values(DEFAULT_CALIBRATIONS).filter(c => c.latitude > 10.6 && c.latitude < 11.2 && c.longitude < 107)
      void Promise.all(defaults.map(async c => {
        try {
          const response = await fetch(`/api/models-3d/calibration/${encodeURIComponent(c.model_name)}`)
          return response.ok ? sanitizeCalibration(await response.json(), c) : c
        } catch { return c }
      })).then(cals => { if (!disposed) m.addLayer(createLandmarkLayer('trip-landmarks', cals)) })
    })
    m.on('dragstart', stop)
    m.on('click', (event: any) => {
      setInspectSearchPin(null)
      latest.current.onSelect(null)
      setMapPoint({ lat: event.lngLat.lat, lon: event.lngLat.lng })
    })
    m.on('error', () => setError(t('tripChat.mapLoadError')))
    return () => { disposed = true; resizeObserver.disconnect(); run.current++; removeMissingImageFallback(); m.remove(); map.current = null }
  }, [t])

  useEffect(() => {
    if (!ready) return
    stop()
    const m = map.current
    const markers: any[] = []
    const { itinerary, places } = props
    itinerary?.days.forEach((d, day) => {
      d.stops.forEach((s, index) => {
        const p = places[s.place_id]; if (!p) return
        const el = document.createElement('button'); el.type = 'button'; el.className = 'trip-pin'
        el.textContent = `${day + 1}.${index + 1}`; el.style.backgroundColor = COLORS[day % COLORS.length]; el.title = p.name
        el.addEventListener('click', event => { event.stopPropagation(); stop(); setMapPoint(null); setInspectSearchPin(null); latest.current.onSelect({ day, stop: index }) })
        markers.push(new goongjs.Marker(el).setLngLat([p.lon, p.lat]).addTo(m))
      })
    })
    props.searchPins.forEach(p => {
      const el = document.createElement('button'); el.type = 'button'; el.className = 'trip-pin trip-pin--searching';
      el.textContent = p.rank_position == null ? '' : String(p.rank_position)
      el.title = p.rank_position == null
        ? p.name
        : `${p.name}, ${t('tripChat.rankPosition', { rank: p.rank_position, total: p.rank_candidate_count ?? '?' })}`
      el.setAttribute('aria-label', locale === 'en' ? `View ${el.title}` : `Xem thông tin ${el.title}`)
      el.addEventListener('click', event => { event.stopPropagation(); stop(); setMapPoint(null); setInspectSearchPin(p); latest.current.onSelect(null) })
      markers.push(new goongjs.Marker(el).setLngLat([p.lon, p.lat]).addTo(m))
    })
    if (itinerary) fit()
    else m.flyTo({ center: props.center, zoom: 12.5, duration: duration(1000) })
    return () => markers.forEach(marker => marker.remove())
  }, [ready, props.itinerary, props.places, props.searchPins, props.center, t, locale])

  useEffect(() => {
    if (!ready || !map.current || walkingVersion === undefined) return
    const m = map.current
    const controller = new AbortController()
    const features: any[] = []
    const update = () => {
      if (controller.signal.aborted) return
      const data = { type: 'FeatureCollection', features: [...features] }
      if (m.getSource('trip-routes')) m.getSource('trip-routes').setData(data)
      else {
        m.addSource('trip-routes', { type: 'geojson', data })
        m.addLayer({ id: 'trip-routes-line', type: 'line', source: 'trip-routes',
          paint: { 'line-color': ['get', 'color'], 'line-width': 4, 'line-opacity': 0.85 } })
      }
    }
    // Clear the previous itinerary even if no new leg is routable or every request fails.
    if (m.getSource('trip-routes')) update()
    const segments = roadSegments(props.itinerary, props.places, travelMode, walkingVersion)
    const previewTime = new Date().toISOString()
    setRoadCredit('')
    setWalkingShown(false)
    setRoadStatus(segments.length ? t('tripChat.loadingRoute') : '')
    let blocked = ''
    let timedOut = false
    let completed = 0; let failed = 0
    let nextIndex = 0
    const worker = async () => {
      while (nextIndex < segments.length) {
        if (controller.signal.aborted) return
        const index = nextIndex++
        const { origin, destination, day, mode, departureAt } = segments[index]
        const key = `${segments[index].networkVersion ?? ''}:${departureAt ?? 'preview'}:${mode}:${origin.lat.toFixed(5)},${origin.lon.toFixed(5)}->${destination.lat.toFixed(5)},${destination.lon.toFixed(5)}`
        try {
          let cached = roadCache.current.get(key)
          if (!cached || Date.now() - cached.at >= 24 * 3600 * 1000) {
            // Stop queuing new requests on quota or credential errors. Cached legs still apply.
            if (blocked && mode !== 'walking') throw new Error(blocked)
            const request = routeRequest(segments[index], previewTime)
            const { data } = await api.post<RouteResult>('/routing/route', request, { signal: controller.signal })
            if (controller.signal.aborted) return
            if (data.reason_code === 'ROUTING_QUOTA_EXCEEDED') {
              blocked = locale === 'en' ? 'Route request limit reached. Try again later.' : 'Đã chạm hạn mức tra cứu tuyến. Vui lòng thử lại sau.'
            } else if (data.reason_code === 'ROUTING_ACCESS_DENIED' || data.reason_code === 'ROUTING_NOT_CONFIGURED') {
              blocked = locale === 'en' ? 'Routing service is unavailable.' : 'Dịch vụ chỉ đường chưa khả dụng.'
            } else if (data.reason_code === 'ROUTING_TIMEOUT') timedOut = true
            if (mode === 'walking' && (data.source !== 'valhalla_pedestrian' || data.network_version !== walkingVersion)) {
              throw new Error('Walking graph unavailable')
            }
            const coordinates = roadCoordinates(data)
            const credit = data.source === 'goong_directions_v2' ? data.attribution || 'Goong Directions' : ''
            cached = { at: Date.now(), coordinates, credit }
            if (roadCache.current.size > 256) roadCache.current.clear()
            roadCache.current.set(key, cached)
          }
          const { coordinates, credit } = cached
          if (credit) setRoadCredit(credit)
          if (mode === 'walking') setWalkingShown(true)
          features.push({ type: 'Feature', properties: { color: COLORS[day % COLORS.length] },
            geometry: { type: 'LineString', coordinates } })
          update()
        } catch { if (controller.signal.aborted) return; failed++ }
        completed++
        if (completed < segments.length) {
          setRoadStatus(locale === 'en'
            ? `Loading route ${completed}/${segments.length}…`
            : `Đang tải tuyến đường ${completed}/${segments.length}…`)
        } else if (blocked) {
          setRoadStatus(blocked)
        } else if (timedOut) {
          setRoadStatus(locale === 'en' ? 'Some route requests timed out.' : 'Một số chặng quá thời gian chờ.')
        } else if (failed) {
          setRoadStatus(locale === 'en'
            ? `${failed}/${segments.length} legs failed to route.`
            : `${failed}/${segments.length} chặng chưa lấy được đường đi.`)
        } else {
          setRoadStatus(t('tripChat.routeLoaded'))
        }
      }
    }
    void Promise.all(Array.from({ length: Math.min(3, segments.length) }, worker))
    return () => controller.abort()
  }, [ready, props.itinerary, props.places, travelMode, walkingVersion, t, locale])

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
    if (ready && selected) map.current.flyTo({ center: [selected.lon, selected.lat], zoom: 16, pitch: 60, duration: duration(1800) })
  }, [ready, selected])

  async function startTour() {
    if (!props.itinerary) return
    const id = ++run.current
    const points = tourStops(props.itinerary)
    for (let i = 0; i < points.length && run.current === id; i++) {
      setTour(i); props.onSelect(points[i])
      const p = props.places[props.itinerary.days[points[i].day].stops[points[i].stop].place_id]
      if (p) map.current?.flyTo({ center: [p.lon, p.lat], pitch: 60, zoom: 16, bearing: 40 * (i + 1), duration: duration(1800) })
      await new Promise(resolve => setTimeout(resolve, duration(1800) + 1200))
    }
    if (run.current === id) { setTour(null); fit() }
  }
  const tourPoint = tour != null && props.itinerary ? tourStops(props.itinerary)[tour] : null

  return <>
    <div ref={container} className="trip-map-surface" />
    {error && !ready && <div className="trip-offline" style={{ left: padding.left, right: padding.right }}>
      <p role="status">{error}</p>
      {props.itinerary?.days.map((day, i) => day.legs.length > 0 && (
        <div key={i}>
          <h3>{locale === 'en' ? 'Day' : 'Ngày'} {i + 1} · {locale === 'en' ? 'Estimated transfers' : 'Các chặng dự kiến'}</h3>
          <DayTransfers day={day} places={props.places} />
        </div>
      ))}
    </div>}
    {error && ready && <p role="status" className="trip-map-notice">{error}</p>}
    {(!error || ready) && <div className="trip-map-controls">
      <small>
        {roadCredit && <><a href="https://help.goong.io/kb/rest-api-v2/directions-rest-api-v2/directions-v2/"
          target="_blank" rel="noopener noreferrer" className="underline">{roadCredit}</a>. </>}
        {walkingShown && <><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer"
          className="underline">© OpenStreetMap contributors, Valhalla</a>. </>}
        {roadStatus || (props.itinerary
          ? (locale === 'en' ? 'No route to display.' : 'Không có tuyến đường để hiển thị.')
          : (locale === 'en' ? 'Select an itinerary to view routes.' : 'Chọn lịch trình để xem đường đi.'))}
        {' '}{walkingVersion
          ? (locale === 'en' ? 'Estimated travel times.' : 'Thời gian di chuyển là ước tính.')
          : locale === 'en'
          ? 'Walking routes are unavailable. Travel times are estimates.'
          : 'Chưa có chỉ đường đi bộ. Thời gian di chuyển là ước tính.'}
      </small>
      {props.itinerary && <button className="btn-line" onClick={tour == null ? startTour : stop} disabled={!ready}>
        {tour == null ? t('tripChat.startTour') : (locale === 'en' ? `Stop at day ${(tourPoint?.day ?? 0) + 1}: ${selected?.name ?? ''}` : `Dừng ở ngày ${(tourPoint?.day ?? 0) + 1}: ${selected?.name ?? ''}`)}
      </button>}
    </div>}
    {(popupPlace || mapPoint) && <aside className="trip-place-popup">
      <button aria-label={t('tripChat.closePlaceInfo')} onClick={() => { setMapPoint(null); setInspectSearchPin(null); props.onSelect(null) }}><X size={18} aria-hidden="true" /></button>
      {popupPlace ? <PlacePopup place={popupPlace} date={props.selected && props.selected !== 'stay' ? props.itinerary?.days[props.selected.day]?.date ?? null : null}
        pinned={!inspectSearchPin && props.pins.includes(popupPlace.id)}
        onPin={!inspectSearchPin && props.onPin ? p => props.onPin!(popupPlace.id, p) : undefined} /> : (
          <div className="grid max-h-[70vh] w-[min(22rem,calc(100vw-2rem))] gap-2 overflow-y-auto bg-[var(--bg-surface)] p-3 text-[var(--text-main)]">
            <h3 className="text-sm font-bold">{t('tripChat.pointConditions')}</h3>
            <p className="text-xs text-[var(--text-muted)]">{mapPoint!.lat.toFixed(5)}, {mapPoint!.lon.toFixed(5)}</p>
            <LocationConditions latitude={mapPoint!.lat} longitude={mapPoint!.lon} />
          </div>
      )}
    </aside>}
  </>
}
