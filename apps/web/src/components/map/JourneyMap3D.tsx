import { useEffect, useRef, useState } from 'react'
import goongjs from '@goongmaps/goong-js'
import '@goongmaps/goong-js/dist/goong-js.css'
import { loadSiteConfig } from '../../api/siteConfig'
import { useTranslation } from '../../i18n'
import { useTheme } from '../../theme'
import { DEFAULT_CALIBRATIONS } from '../3d/landmark/types'
import { createLandmarkLayer } from '../trip/landmarkLayer'
import { GOONG_MAPTILES_KEY } from './goongConfig'
import { GOONG_STYLES } from './GoongTileLayer'
import { ROUTE_COLOR, type MapPoint, type MapRoute } from './MapAdapter'
import { installMissingStyleImageFallback } from './missingStyleImages'

const landmarks = Object.values(DEFAULT_CALIBRATIONS).filter((c) => c.latitude > 10.6 && c.latitude < 11.2 && c.longitude < 107)

/** The journey on the real city map, tilted, with the landmark models in place. */
export function JourneyMap3D({ points, routes, selectedId, onSelect }: {
  points: MapPoint[]
  routes: MapRoute[]
  selectedId?: string
  onSelect?: (id: string) => void
}) {
  const { locale } = useTranslation()
  const dark = useTheme() !== 'light'
  const box = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<any>(null)
  const [failed, setFailed] = useState(false)
  const select = useRef(onSelect)
  select.current = onSelect
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches

  useEffect(() => {
    let m: any
    let cleanup = () => {}
    let active = true
    setFailed(false)
    void loadSiteConfig().then((cfg) => {
      if (!active || !box.current) return
      try {
        goongjs.accessToken = cfg.maptiles_key || GOONG_MAPTILES_KEY
        m = new goongjs.Map({ container: box.current, style: dark ? GOONG_STYLES.dark : GOONG_STYLES.streets, center: [106.6996, 10.7756], zoom: 14, pitch: 58, bearing: -20 })
      } catch {
        setFailed(true)
        return
      }
      const restoreImages = installMissingStyleImageFallback(m)
      const resize = new ResizeObserver(() => m.resize())
      resize.observe(box.current)
      cleanup = () => { resize.disconnect(); restoreImages() }
      m.on('error', () => { if (active && !m.loaded()) setFailed(true) })
      m.on('load', () => {
        if (!active) return
        setFailed(false)
        m.addLayer(createLandmarkLayer('journey-landmarks', landmarks))
        setMap(m)
      })
    })
    return () => { active = false; setMap(null); cleanup(); m?.remove() }
  }, [dark])

  useEffect(() => {
    if (!map) return
    const data = {
      type: 'FeatureCollection',
      features: routes.map((route) => ({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: route.coordinates.map(([lat, lon]) => [lon, lat]) } })),
    }
    if (map.getSource('journey')) map.getSource('journey').setData(data)
    else {
      map.addSource('journey', { type: 'geojson', data })
      const layout = { 'line-cap': 'round', 'line-join': 'round' }
      map.addLayer({ id: 'journey-case', type: 'line', source: 'journey', layout, paint: { 'line-color': '#ffffff', 'line-width': 9 } }, 'journey-landmarks')
      map.addLayer({ id: 'journey-line', type: 'line', source: 'journey', layout, paint: { 'line-color': ROUTE_COLOR, 'line-width': 5 } }, 'journey-landmarks')
    }
    const all = [...points.map((p) => [p.longitude, p.latitude]), ...routes.flatMap((r) => r.coordinates.map(([lat, lon]) => [lon, lat]))]
    if (all.length > 1) {
      const bounds = new goongjs.LngLatBounds()
      all.forEach((c) => bounds.extend(c as [number, number]))
      map.fitBounds(bounds, { padding: 70, maxZoom: 16, pitch: 58, bearing: -20, duration: 0 })
    }
  }, [map, points, routes])

  useEffect(() => {
    if (!map) return
    const markers = points.map((point) => {
      const el = document.createElement('button')
      el.type = 'button'
      el.className = `map-plate ${point.id === selectedId ? 'is-active' : ''}`
      el.textContent = point.number ? String(point.number) : '•'
      el.setAttribute('aria-label', point.name)
      el.title = point.name
      el.addEventListener('click', (event) => { event.stopPropagation(); select.current?.(point.id) })
      return new goongjs.Marker({ element: el, anchor: 'bottom' }).setLngLat([point.longitude, point.latitude]).addTo(map)
    })
    const selected = points.find((p) => p.id === selectedId)
    if (selected) map.flyTo({ center: [selected.longitude, selected.latitude], zoom: 16, duration: still ? 0 : 900 })
    return () => markers.forEach((marker) => marker.remove())
  }, [map, points, selectedId, still])

  return <>
    <div ref={box} className="journey-map-3d" />
    {failed && <p className="nx-no-basemap" role="status">{locale === 'vi' ? 'Chưa tải được bản đồ 3D. Hãy dùng bản đồ 2D.' : 'The 3D map is unavailable. Use the 2D map.'}</p>}
  </>
}
