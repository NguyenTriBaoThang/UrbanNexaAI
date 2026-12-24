import { useTheme } from '../../theme'
import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { Marker, MapContainer, Polyline, Popup, useMap } from 'react-leaflet'
import { GOONG_STYLES, GoongTileLayer } from './GoongTileLayer'
import type { LatLngExpression } from 'leaflet'
import { divIcon } from 'leaflet'
import { Layers, Box, Maximize2, Minimize2, RotateCcw } from 'lucide-react'
import { Link } from 'react-router-dom'
import { JourneyMap3D } from './JourneyMap3D'
import { Map3DLandmarkViewer } from '../3d/Map3DLandmarkViewer'
import { DEFAULT_CALIBRATIONS, type ModelCalibration } from '../3d/landmark/types'
import { api } from '../../api/client'
import { useTranslation } from '../../i18n'
import { areaLabel, categoryHue } from '../../categories'

/** One line colour: stop numbers, not hues, tell the legs apart. */
export const ROUTE_COLOR = '#2a639c'

export interface MapPoint {
  id: string
  placeId?: string
  latitude: number
  longitude: number
  name: string
  category?: string
  number?: number
  imageUrl?: string
  priceVnd?: number
  district?: string | null
  type?: 'origin' | 'stop' | 'destination'
  time?: string
  address?: string
}

export interface MapRoute {
  id: string
  coordinates: [number, number][]
  color?: string
  fromName?: string
  toName?: string
  legIndex?: number
  durationMin?: number
  distanceM?: number
}

const EMPTY_ROUTES: MapRoute[] = []

function escapeHtml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}

function MapViewController({
  selectedPoint,
  resetCounter,
  allPositions,
}: {
  selectedPoint?: MapPoint
  resetCounter: number
  allPositions: [number, number][]
}) {
  const map = useMap()

  useEffect(() => {
    map.invalidateSize()
    const timer = setTimeout(() => map.invalidateSize(), 250)
    return () => clearTimeout(timer)
  }, [map])

  // The wheel scrolls the page until the traveler clicks into the map.
  useEffect(() => {
    const on = () => { map.scrollWheelZoom.enable() }
    const off = () => { map.scrollWheelZoom.disable() }
    map.on('click dragstart', on).on('mouseout', off)
    return () => { map.off('click dragstart', on).off('mouseout', off) }
  }, [map])

  useEffect(() => {
    if (selectedPoint) {
      map.flyTo([selectedPoint.latitude, selectedPoint.longitude], Math.max(map.getZoom(), 15), {
        duration: 0.8,
        easeLinearity: 0.25,
      })
    }
  }, [selectedPoint, map])

  useEffect(() => {
    if (resetCounter > 0 && allPositions.length > 1) {
      map.fitBounds(allPositions, { padding: [48, 48], maxZoom: 15 })
    }
  }, [resetCounter, map, allPositions])

  return null
}

function InitialBoundsFitter({ points, routes }: { points: MapPoint[]; routes: MapRoute[] }) {
  const map = useMap()
  const fingerprint = `${points.map((p) => `${p.latitude},${p.longitude}`).join('|')}::${routes.map((r) => r.coordinates.map(([lat, lon]) => `${lat},${lon}`).join(';')).join('|')}`

  useEffect(() => {
    const positions = [
      ...points.map((point) => [point.latitude, point.longitude] as [number, number]),
      ...routes.flatMap((route) => route.coordinates),
    ]
    if (positions.length > 1) {
      map.fitBounds(positions, { padding: [42, 42], maxZoom: 15 })
    }
  }, [map, fingerprint])

  return null
}

const TILE_PRESETS = [
  { vi: 'Đường phố', en: 'Streets', styleUrl: GOONG_STYLES.streets },
  { vi: 'Vệ tinh', en: 'Satellite', styleUrl: GOONG_STYLES.satellite },
  { vi: 'Nền tối', en: 'Dark', styleUrl: GOONG_STYLES.dark },
]

/** Callers build these lists while rendering. Keep the same list until its content changes, so the camera stays where the traveller left it. */
function useSame<T>(value: T): T {
  const key = JSON.stringify(value)
  const kept = useRef({ key, value })
  if (kept.current.key !== key) kept.current = { key, value }
  return kept.current.value
}

export function MapAdapter({
  points: givenPoints,
  selectedId,
  onSelect,
  routes: givenRoutes = EMPTY_ROUTES,
  pointSourceLabel,
  mapFooterLabel,
  className = '',
  compact = false,
  showJourneyTracker = true,
  isExpanded = false,
  onExpandToggle,
  webgl3d = false,
  selectedLandmarkId,
  onLandmarkChange,
}: {
  points: MapPoint[]
  selectedId?: string
  onSelect?: (id: string) => void
  routes?: MapRoute[]
  pointSourceLabel?: string
  mapFooterLabel?: string
  className?: string
  compact?: boolean
  showJourneyTracker?: boolean
  isExpanded?: boolean
  onExpandToggle?: () => void
  webgl3d?: boolean
  selectedLandmarkId?: string
  onLandmarkChange?: (modelId: string) => void
}) {
  const points = useSame(givenPoints)
  const routes = useSame(givenRoutes)
  const { locale, formatCurrency } = useTranslation()
  const tr = (vi: string, en: string) => (locale === 'vi' ? vi : en)
  const theme = useTheme()
  const [chosenTile, setTile] = useState<number | null>(null)
  const tile = chosenTile ?? (theme === 'dark' ? 2 : 0)
  const [resetCounter, setResetCounter] = useState(0)
  const [is3D, setIs3D] = useState(false)
  const [landmarkCalibrations, setLandmarkCalibrations] = useState<Record<string, ModelCalibration>>(DEFAULT_CALIBRATIONS)
  const selected = points.find((point) => point.id === selectedId)
  const activeLandmarkId = selectedLandmarkId && landmarkCalibrations[selectedLandmarkId]
    ? selectedLandmarkId
    : 'nhathoducba'
  const activeLandmark = landmarkCalibrations[activeLandmarkId] ?? DEFAULT_CALIBRATIONS.nhathoducba
  const center: LatLngExpression = [10.775, 106.7]

  useEffect(() => {
    if (!webgl3d) return
    let active = true
    api.get<Record<string, ModelCalibration>>('/models-3d/calibration')
      .then(({ data }) => {
        if (active && data && typeof data === 'object') {
          setLandmarkCalibrations({ ...DEFAULT_CALIBRATIONS, ...data })
        }
      })
      .catch(() => {
        // Built-in landmark models remain available when the API is offline.
      })
    return () => { active = false }
  }, [webgl3d])

  const allPositions = useMemo<[number, number][]>(() => [
    ...points.map((p) => [p.latitude, p.longitude] as [number, number]),
    ...routes.flatMap((r) => r.coordinates),
  ], [points, routes])

  const hasEndpoints = points.some((p) => p.type === 'origin' || p.type === 'destination')
  const endpoint = (point: MapPoint) =>
    point.type === 'origin' || point.id.includes('origin') ? tr('Đi', 'Start')
      : point.type === 'destination' || point.id.includes('destination') ? tr('Về', 'End') : ''

  // A new icon makes Leaflet reopen the card and pull the map back to it, so pins are rebuilt only when they change.
  const select = useRef(onSelect)
  select.current = onSelect
  const pins = useMemo(() => points.map((point) => {
    const active = point.id === selectedId
    const text = endpoint(point) || (point.number ? String(point.number) : '')
    const icon = divIcon({
      className: 'map-pin',
      html: `<span data-hue="${categoryHue(point.category)}" class="map-plate ${active ? 'is-active' : ''} ${text ? '' : 'is-blank'}">${text}</span><span class="map-pin-name">${escapeHtml(point.name)}${point.time ? ` <time>${escapeHtml(point.time)}</time>` : ''}</span>`,
      iconSize: [44, 44],
      iconAnchor: [22, 22],
      popupAnchor: [0, -16],
    })
    return (
      <Marker key={point.id} position={[point.latitude, point.longitude]} icon={icon} title={point.name} alt={point.name} zIndexOffset={active ? 1000 : 0} eventHandlers={{ click: () => select.current?.(point.id) }}>
        <Popup className="map-card">
          {point.imageUrl && <img src={point.imageUrl} alt="" loading="lazy" onError={(e) => { e.currentTarget.hidden = true }} />}
          <strong>{point.name}</strong>
          <span>{point.address || areaLabel(point.district) || pointSourceLabel || tr('TP. Hồ Chí Minh', 'Ho Chi Minh City')}</span>
          {point.time && <span>{point.time}</span>}
          {point.priceVnd !== undefined && <span>{point.priceVnd > 0 ? formatCurrency(point.priceVnd) : tr('Miễn phí', 'Free')}</span>}
          {point.placeId && <Link to={`/places/${encodeURIComponent(point.placeId)}`} onClick={(event) => event.stopPropagation()}>{tr('Xem địa điểm', 'View place')}</Link>}
        </Popup>
      </Marker>
    )
  }), [points, selectedId, locale, pointSourceLabel])

  return (
    <div className={`map-frame ${isExpanded ? 'is-expanded' : ''} ${compact ? 'is-compact' : ''} ${className}`}>
      {showJourneyTracker && hasEndpoints && points.length > 1 && (
        <ol className="map-stops">
          {points.map((point, idx) => (
            <li key={point.id}>
              <button type="button" aria-pressed={point.id === selectedId} onClick={() => onSelect?.(point.id)}>
                <span className="map-plate" data-hue={categoryHue(point.category)}>{endpoint(point) || (point.number ?? idx + 1)}</span>
                <span>{point.name}</span>
              </button>
              {idx < points.length - 1 && routes[idx]?.durationMin ? <small>{routes[idx].durationMin} {tr('phút', 'min')}</small> : null}
            </li>
          ))}
        </ol>
      )}

      <div className="map-stage">
        {is3D ? (
          webgl3d ? (
            <Map3DLandmarkViewer key={activeLandmarkId} modelId={activeLandmarkId} defaultCalibration={activeLandmark} readOnly className="h-full" />
          ) : (
            <JourneyMap3D points={points} routes={routes} selectedId={selectedId} onSelect={onSelect} />
          )
        ) : (
          <MapContainer center={center} zoom={13} scrollWheelZoom={false} className="map-canvas-3d" style={{ height: '100%', width: '100%' }}>
            <GoongTileLayer styleUrl={TILE_PRESETS[tile].styleUrl} />
            <InitialBoundsFitter points={points} routes={routes} />
            <MapViewController selectedPoint={selected} resetCounter={resetCounter} allPositions={allPositions} />

            {routes.map((route, idx) => (
              <Fragment key={route.id || `leg-${idx}`}>
                <Polyline positions={route.coordinates} pathOptions={{ color: '#ffffff', weight: 9, opacity: 1, lineCap: 'round', lineJoin: 'round' }} />
                <Polyline positions={route.coordinates} pathOptions={{ color: route.color || ROUTE_COLOR, weight: 5, opacity: 1, lineCap: 'round', lineJoin: 'round' }} />
              </Fragment>
            ))}

            {pins}
          </MapContainer>
        )}

        <div className="map-tools">
          {is3D && webgl3d && (
            <select aria-label={tr('Chọn mô hình 3D', 'Choose a 3D model')} value={activeLandmarkId} onChange={(event) => onLandmarkChange?.(event.target.value)}>
              {Object.entries(landmarkCalibrations).map(([id, landmark]) => <option key={id} value={id}>{landmark.display_name}</option>)}
            </select>
          )}
          {!is3D && <>
            <button type="button" onClick={() => setResetCounter((c) => c + 1)} title={tr('Xem toàn bộ các điểm', 'Fit all points')}>
              <RotateCcw size={16} aria-hidden="true" /> <span>{tr('Toàn cảnh', 'Fit all')}</span>
            </button>
            <button type="button" onClick={() => setTile((tile + 1) % TILE_PRESETS.length)} title={tr('Đổi nền bản đồ', 'Change basemap')}>
              <Layers size={16} aria-hidden="true" /> <span>{TILE_PRESETS[tile][locale === 'vi' ? 'vi' : 'en']}</span>
            </button>
          </>}
          {onExpandToggle && (
            <button type="button" onClick={onExpandToggle}>
              {isExpanded ? <Minimize2 size={16} aria-hidden="true" /> : <Maximize2 size={16} aria-hidden="true" />}
              <span>{isExpanded ? tr('Thu nhỏ', 'Shrink') : tr('Mở rộng', 'Expand')}</span>
            </button>
          )}
          <button type="button" className="is-main" onClick={() => setIs3D((current) => !current)} aria-pressed={is3D}>
            {is3D ? <Layers size={16} aria-hidden="true" /> : <Box size={16} aria-hidden="true" />}
            <span>{is3D ? tr('Bản đồ 2D', '2D map') : tr('Xem 3D', '3D view')}</span>
          </button>
        </div>
      </div>

      {!(is3D && webgl3d) && <p className="map-foot">{mapFooterLabel || tr('Vị trí theo danh mục. Kiểm tra nguồn thông tin trước chuyến đi.', 'Positions come from the catalog. Check the source before you go.')}</p>}
    </div>
  )
}
