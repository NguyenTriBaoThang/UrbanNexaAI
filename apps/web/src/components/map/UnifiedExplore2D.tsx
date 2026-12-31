import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { CircleMarker, MapContainer, Polygon, Popup, useMap, useMapEvents } from 'react-leaflet'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import {
  Box,
  Check,
  CloudRain,
  Compass,
  Copy,
  DoorOpen,
  ExternalLink,
  Layers,
  LocateFixed,
  MapPin,
  Navigation,
  PlusCircle,
  Search,
  Sparkles,
  X,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, getPOIs, getRoutingContext } from '../../api/client'
import { areaLabel, categoryHue } from '../../categories'
import { useTranslation } from '../../i18n'
import { useSharedSelection } from '../../lib/sharedState'
import {
  resolvePoiTargetEntrance,
  sanitizeMapText,
  type TwinPOI,
} from '../../lib/digitalTwinEngine'
import {
  resolveInteriorSceneForPOI,
  type InteriorSceneConfig,
} from '../3d/interiorRegistry'
import { Walkthrough3D } from '../3d/Walkthrough3D'
import { leafletPolygons, type SurfaceGeometry } from '../trip/directions'
import { GoongTileLayer, type GoongStyleKey } from './GoongTileLayer'
import type { POI } from '../../types'

interface FootprintFeature {
  type: 'Feature'
  id: string
  properties: {
    footprint_id: string
    poi_id: string
    poi_name?: string
    linked_poi_ids: string[]
    glb_id: string | null
    height_m: number | null
    render_height_m: number
    height_estimated: boolean
    levels: number | null
    source_ref: string
  }
  geometry: SurfaceGeometry
}

interface PublicH3Cell {
  h3_cell: string
  resolution: number
  boundary_geojson: { type: 'Polygon'; coordinates: number[][][] }
  published_poi_count: number
  verified_poi_count: number
}

interface RoutingContextPayload {
  status?: 'ok' | 'unknown' | 'stale'
  weather?: { temperature_c?: number | null; precipitation_mm?: number | null } | null
  flood?: { status?: string; risk_state?: string }
  source?: string | null
  observed_at?: string | null
}

const SAIGON_CENTER: [number, number] = [10.7765, 106.6995]
const DEFAULT_BBOX = {
  minLat: 10.755,
  minLon: 106.675,
  maxLat: 10.805,
  maxLon: 106.725,
}

type FilterKey = 'all' | 'interior3d' | 'food' | 'heritage' | 'cafe' | 'stay' | 'nature'

const FILTER_CHIPS: Array<{ id: FilterKey; vi: string; en: string; matches?: string[] }> = [
  { id: 'all', vi: 'Tất cả', en: 'All' },
  { id: 'interior3d', vi: 'Có 3D bên trong', en: '3D Inside' },
  { id: 'heritage', vi: 'Di sản & Văn hóa', en: 'Heritage', matches: ['tham-quan', 'culture', 'heritage', 'local_life', 'sightseeing'] },
  { id: 'food', vi: 'Ăn uống', en: 'Food', matches: ['an-uong', 'food'] },
  { id: 'cafe', vi: 'Cà phê', en: 'Cafe', matches: ['cafe', 'coffee'] },
  { id: 'stay', vi: 'Lưu trú', en: 'Stays', matches: ['cho-o', 'accommodation'] },
  { id: 'nature', vi: 'Thiên nhiên', en: 'Nature', matches: ['nature', 'relaxation'] },
]

function MapCameraController({
  target,
  resetTick,
}: {
  target: { lat: number; lon: number; zoom?: number; tick: number } | null
  resetTick: number
}) {
  const map = useMap()

  useEffect(() => {
    if (!target) return
    map.flyTo([target.lat, target.lon], target.zoom ?? 16, { duration: 0.65 })
  }, [map, target])

  useEffect(() => {
    if (resetTick === 0) return
    map.flyTo(SAIGON_CENTER, 15, { duration: 0.65 })
  }, [map, resetTick])

  return null
}

function MapClickCoordPicker({ onPick }: { onPick: (lat: number, lon: number) => void }) {
  useMapEvents({
    click(e) {
      onPick(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)))
    },
  })
  return null
}

function resolveCover(poi?: POI | null): string | null {
  if (!poi) return null
  const localDetail = poi.details?.images?.find((img) => img.local_url?.startsWith('/images/'))
  if (localDetail?.local_url) return localDetail.local_url
  const firstLocal = poi.image_urls?.find((u) => u.startsWith('/images/'))
  if (firstLocal) return firstLocal
  return poi.image_urls?.[0] ?? null
}

interface UnifiedExplore2DProps {
  basemapStyle: GoongStyleKey
  onBasemapStyleChange: (style: GoongStyleKey) => void
  onNavigateDirections: (poiId: string) => void
  onOpenLandmark3D: (landmarkId: string, poiId?: string) => void
  onContributeAtPoint?: (lat: number, lon: number) => void
}

export function UnifiedExplore2D({
  basemapStyle,
  onBasemapStyleChange,
  onNavigateDirections,
  onOpenLandmark3D,
  onContributeAtPoint,
}: UnifiedExplore2DProps) {
  const { locale } = useTranslation()
  const vi = locale === 'vi'
  const { selection, selectPOI, selectEntrance } = useSharedSelection()

  const [twinPois, setTwinPois] = useState<TwinPOI[]>([])
  const [catalogPois, setCatalogPois] = useState<POI[]>([])
  const [footprints, setFootprints] = useState<FootprintFeature[]>([])
  const [h3Cells, setH3Cells] = useState<PublicH3Cell[]>([])
  const [routingContext, setRoutingContext] = useState<RoutingContextPayload | null>(null)
  const [loading, setLoading] = useState(true)

  const [searchText, setSearchText] = useState('')
  const [searchFocused, setSearchFocused] = useState(false)
  const [activeFilter, setActiveFilter] = useState<FilterKey>('all')
  const [layersOpen, setLayersOpen] = useState(false)
  const [showFootprints, setShowFootprints] = useState(true)
  const [showH3Overlay, setShowH3Overlay] = useState(false)
  const [h3Opacity, setH3Opacity] = useState(0.32)
  const [showWeather, setShowWeather] = useState(true)

  const [userGps, setUserGps] = useState<[number, number] | null>(null)
  const [gpsModalOpen, setGpsModalOpen] = useState(false)
  const [gpsNote, setGpsNote] = useState('')
  const [flyTarget, setFlyTarget] = useState<{ lat: number; lon: number; zoom?: number; tick: number } | null>(null)
  const [resetTick, setResetTick] = useState(0)
  const [activeInterior, setActiveInterior] = useState<InteriorSceneConfig | null>(null)
  const [cardDismissedId, setCardDismissedId] = useState<string | null>(null)
  const [pickedCoord, setPickedCoord] = useState<{ lat: number; lon: number } | null>(null)
  const [coordCopied, setCoordCopied] = useState(false)

  const layersPopoverRef = useRef<HTMLDivElement>(null)
  const searchBoxRef = useRef<HTMLDivElement>(null)

  const [sceneError, setSceneError] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    const bbox = `${DEFAULT_BBOX.minLat},${DEFAULT_BBOX.minLon},${DEFAULT_BBOX.maxLat},${DEFAULT_BBOX.maxLon}`
    const scene = api.get<{
      pois: TwinPOI[]
      footprints: { features: FootprintFeature[] }
      h3_cells: PublicH3Cell[]
    }>('/digital-twin/scene', { params: { bbox, page_size: 150, include_h3: true }, signal })
      .then(({ data }) => {
        if (signal.aborted) return
        setTwinPois(data.pois)
        setFootprints(data.footprints.features)
        setH3Cells(data.h3_cells)
      })
      .catch(() => { if (!signal.aborted) setSceneError(true) })

    const catalog = getPOIs('citywide').then((pois) => {
      if (!signal.aborted) setCatalogPois(pois)
    })
    void Promise.allSettled([scene, catalog]).then(() => {
      if (!signal.aborted) setLoading(false)
    })
    // A slow weather provider should never block the map or the place search.
    void getRoutingContext(SAIGON_CENTER[0], SAIGON_CENTER[1])
      .then((context) => { if (!signal.aborted) setRoutingContext(context) })
      .catch(() => { if (!signal.aborted) setRoutingContext(null) })
    return () => controller.abort()
  }, [])

  // Close popovers on outside click / Escape
  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (layersPopoverRef.current && !layersPopoverRef.current.contains(e.target as Node)) {
        setLayersOpen(false)
      }
      if (searchBoxRef.current && !searchBoxRef.current.contains(e.target as Node)) {
        setSearchFocused(false)
      }
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setLayersOpen(false)
        setSearchFocused(false)
        setGpsModalOpen(false)
      }
    }
    document.addEventListener('mousedown', onDocClick)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDocClick)
      document.removeEventListener('keydown', onKey)
    }
  }, [])

  // Merge catalog POIs with TwinPOI entrances/3D metadata so citywide POIs (including Phu Quoc / Cat Cafe) all work seamlessly
  const twinById = useMemo(() => new Map(twinPois.map((p) => [p.id, p])), [twinPois])
  const catalogById = useMemo(() => new Map(catalogPois.map((p) => [p.id, p])), [catalogPois])
  const glbByPoiId = useMemo(() => {
    const m = new Map<string, string>()
    for (const fp of footprints) {
      const { glb_id, poi_id, linked_poi_ids } = fp.properties
      if (!glb_id) continue
      for (const id of [poi_id, ...linked_poi_ids]) if (id) m.set(id, glb_id)
    }
    return m
  }, [footprints])

  const mergedPois = useMemo(() => {
    const seenIds = new Set<string>()
    const seenByName = new Map<string, Array<{ lat: number; lon: number; idx: number }>>()
    const result: Array<{
      id: string
      name: string
      category: string
      district: string
      address: string
      latitude: number
      longitude: number
      opening_hours?: string | null
      min_price_vnd?: number | null
      coverUrl: string | null
      interiorScene: InteriorSceneConfig | null
      glbId: string | null
      twin: TwinPOI | null
    }> = []

    const pushPoi = (cat: POI | null, twin: TwinPOI | null) => {
      const id = cat?.id ?? twin?.id
      if (!id || seenIds.has(id)) return
      const name = (cat?.name ?? twin!.name).trim()
      const lat = cat?.latitude ?? twin!.latitude
      const lon = cat?.longitude ?? twin!.longitude
      const normName = name.toLocaleLowerCase('vi')
      const sameName = seenByName.get(normName) ?? []
      const dup = sameName.find((o) => Math.hypot(o.lat - lat, o.lon - lon) < 0.0025)
      if (dup) {
        // Merge twin entrances/cover into the kept record if missing
        const kept = result[dup.idx]
        if (!kept.twin && twin) kept.twin = twin
        if (!kept.coverUrl) kept.coverUrl = resolveCover(cat)
        if (!kept.interiorScene) kept.interiorScene = resolveInteriorSceneForPOI(cat ?? (twin ? { id: twin.id, name: twin.name } : null))
        seenIds.add(id)
        return
      }
      seenIds.add(id)
      const interiorScene = resolveInteriorSceneForPOI(cat ?? (twin ? { id: twin.id, name: twin.name } : null))
      const glbId = glbByPoiId.get(id) ?? interiorScene?.landmarkId ?? null
      const idx = result.length
      result.push({
        id,
        name,
        category: cat?.category ?? twin?.category ?? 'tham-quan',
        district: areaLabel(cat?.district),
        address: cat?.address ?? twin?.address ?? '',
        latitude: lat,
        longitude: lon,
        opening_hours: twin?.opening_hours ?? (typeof cat?.opening_hours === 'string' ? cat.opening_hours : null),
        min_price_vnd: twin?.min_price_vnd ?? cat?.ticket_price_vnd ?? null,
        coverUrl: resolveCover(cat),
        interiorScene,
        glbId,
        twin,
      })
      seenByName.set(normName, [...sameName, { lat, lon, idx }])
    }

    // Prioritize 3D interior POIs and landmarks first so they are always rendered in the top slice
    const sortedCatalog = [...catalogPois].sort((a, b) => {
      const a3d = resolveInteriorSceneForPOI(a) ? 1 : 0
      const b3d = resolveInteriorSceneForPOI(b) ? 1 : 0
      if (a3d !== b3d) return b3d - a3d
      const aLm = a.is_landmark ? 1 : 0
      const bLm = b.is_landmark ? 1 : 0
      return bLm - aLm
    })

    for (const c of sortedCatalog) pushPoi(c, twinById.get(c.id) ?? null)
    for (const t of twinPois) pushPoi(catalogById.get(t.id) ?? null, t)
    return result
  }, [catalogPois, twinPois, twinById, catalogById, glbByPoiId])

  const filteredPois = useMemo(() => {
    const q = searchText.trim().toLocaleLowerCase('vi')
    const filterDef = FILTER_CHIPS.find((f) => f.id === activeFilter)
    return mergedPois.filter((p) => {
      if (activeFilter === 'interior3d' && !p.interiorScene) return false
      if (filterDef?.matches && !filterDef.matches.includes(p.category)) return false
      if (!q) return true
      const hay = `${p.name} ${p.address} ${p.district} ${p.category}`.toLocaleLowerCase('vi')
      return hay.includes(q)
    })
  }, [mergedPois, searchText, activeFilter])

  const selectedPoi = useMemo(() => {
    if (!selection.selectedPOIId || cardDismissedId === selection.selectedPOIId) return null
    return mergedPois.find((p) => p.id === selection.selectedPOIId) ?? null
  }, [mergedPois, selection.selectedPOIId, cardDismissedId])

  const handlePickPoi = useCallback(
    (poi: (typeof mergedPois)[number], fly = true) => {
      setCardDismissedId(null)
      setSearchFocused(false)
      const gate = poi.twin ? resolvePoiTargetEntrance(poi.twin) : null
      selectPOI(poi.id, gate?.entranceId ?? null)
      if (fly) {
        setFlyTarget({
          lat: gate?.latitude ?? poi.latitude,
          lon: gate?.longitude ?? poi.longitude,
          zoom: poi.interiorScene ? 16 : 15,
          tick: Date.now(),
        })
      }
    },
    [selectPOI],
  )

  const handleConfirmGps = () => {
    setGpsModalOpen(false)
    if (!navigator.geolocation) {
      setGpsNote(vi ? 'Trình duyệt không hỗ trợ định vị GPS.' : 'Browser geolocation unavailable.')
      return
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const coords: [number, number] = [pos.coords.latitude, pos.coords.longitude]
        setUserGps(coords)
        setFlyTarget({ lat: coords[0], lon: coords[1], zoom: 16, tick: Date.now() })
        setGpsNote(vi ? `Vị trí hiện tại: ${coords[0].toFixed(4)}, ${coords[1].toFixed(4)}` : `Located: ${coords[0].toFixed(4)}, ${coords[1].toFixed(4)}`)
      },
      () => {
        setGpsNote(vi ? 'Chưa lấy được vị trí GPS. Bạn vẫn có thể xem bản đồ bình thường.' : 'Could not read GPS location.')
      },
      { timeout: 6000 },
    )
  }

  const weatherText = useMemo(() => {
    if (!routingContext?.weather) return null
    const parts: string[] = []
    if (routingContext.weather.temperature_c != null) parts.push(`${Math.round(routingContext.weather.temperature_c)}°C`)
    if (routingContext.weather.precipitation_mm != null) {
      parts.push(routingContext.weather.precipitation_mm > 0 ? `${routingContext.weather.precipitation_mm} mm` : vi ? 'Trời khô' : 'Dry')
    }
    if (routingContext.flood?.status === 'ok' && routingContext.flood.risk_state && routingContext.flood.risk_state !== 'unknown') {
      parts.push(`${vi ? 'Ngập' : 'Flood'}: ${sanitizeMapText(routingContext.flood.risk_state)}`)
    }
    return parts.join(' · ')
  }, [routingContext, vi])

  return (
    <div className="umap-canvas-wrap">
      <MapContainer center={SAIGON_CENTER} zoom={15} className="umap-leaflet" zoomControl={false}>
        <GoongTileLayer styleKey={basemapStyle} />
        <MapCameraController target={flyTarget} resetTick={resetTick} />

        {/* Public H3 Density Overlay */}
        {showH3Overlay &&
          h3Cells.map((cell) => {
            const ring = leafletPolygons(cell.boundary_geojson)
            return (
              <Polygon
                key={cell.h3_cell}
                positions={ring}
                pathOptions={{
                  color: '#2a639c',
                  weight: 1.4,
                  fillColor: '#2a639c',
                  fillOpacity: h3Opacity,
                }}
              >
                <Popup>
                  <div className="text-xs text-ink">
                    <strong>{cell.published_poi_count}</strong> {vi ? 'địa điểm trong ô H3 này' : 'places in this H3 cell'}
                  </div>
                </Popup>
              </Polygon>
            )
          })}

        {/* Building Footprints */}
        {showFootprints &&
          footprints.map((fp) => {
            const ring = leafletPolygons(fp.geometry)
            const isSel = fp.properties.poi_id === selection.selectedPOIId
            return (
              <Polygon
                key={fp.id}
                positions={ring}
                pathOptions={{
                  color: isSel ? '#0f766e' : '#2a639c',
                  weight: isSel ? 3 : 1.6,
                  fillColor: fp.properties.height_estimated ? '#94a3b8' : '#2a639c',
                  fillOpacity: isSel ? 0.45 : 0.22,
                }}
                eventHandlers={{
                  click: () => {
                    const matched = mergedPois.find((p) => p.id === fp.properties.poi_id)
                    if (matched) handlePickPoi(matched, false)
                  },
                }}
              >
                <Popup>
                  <div className="space-y-1 text-xs text-ink">
                    <p className="font-bold">{sanitizeMapText(fp.properties.poi_name || 'Khối công trình')}</p>
                    <p>
                      {vi ? 'Chiều cao:' : 'Height:'}{' '}
                      <strong>
                        {fp.properties.render_height_m} m{' '}
                        {fp.properties.height_estimated ? (vi ? '(Ước tính)' : '(Estimated)') : (vi ? '(Đo thực tế)' : '(Measured)')}
                      </strong>
                    </p>
                  </div>
                </Popup>
              </Polygon>
            )
          })}

        {/* POI Markers */}
        {filteredPois.slice(0, 140).map((poi) => {
          const isSelected = selection.selectedPOIId === poi.id
          const has3d = Boolean(poi.interiorScene)
          const gate = poi.twin
            ? resolvePoiTargetEntrance(poi.twin, isSelected ? selection.selectedEntranceId : null)
            : null
          const lat = gate?.latitude ?? poi.latitude
          const lon = gate?.longitude ?? poi.longitude
          return (
            <CircleMarker
              key={poi.id}
              center={[lat, lon]}
              radius={isSelected ? 10 : has3d ? 8 : 6}
              pathOptions={{
                color: isSelected ? '#111a24' : '#ffffff',
                weight: isSelected ? 2.5 : 1.8,
                fillColor: isSelected ? '#f59e0b' : has3d ? '#0f766e' : '#2a639c',
                fillOpacity: 0.95,
              }}
              eventHandlers={{
                click: (e) => {
                  L.DomEvent.stopPropagation(e)
                  setPickedCoord(null)
                  handlePickPoi(poi, false)
                },
              }}
            />
          )
        })}

        <MapClickCoordPicker
          onPick={(lat, lon) => {
            setPickedCoord({ lat, lon })
            setCoordCopied(false)
          }}
        />

        {pickedCoord && (
          <CircleMarker
            center={[pickedCoord.lat, pickedCoord.lon]}
            radius={9}
            pathOptions={{ color: '#ffffff', weight: 2.5, fillColor: '#f59e0b', fillOpacity: 0.95 }}
          />
        )}

        {userGps && (
          <CircleMarker
            center={userGps}
            radius={8}
            pathOptions={{ color: '#ffffff', weight: 2.5, fillColor: '#2563eb', fillOpacity: 1 }}
          />
        )}
      </MapContainer>

      {/* Bottom-center floating Lat/Lon Coordinate Picker Bar */}
      {pickedCoord && (
        <div
          className="absolute bottom-5 left-1/2 z-[450] flex max-w-[94vw] -translate-x-1/2 flex-wrap items-center gap-2 rounded-2xl border border-line bg-sheet/95 px-3.5 py-2 text-xs shadow-2xl backdrop-blur"
          role="status"
          aria-live="polite"
        >
          <MapPin size={15} className="shrink-0 text-amber-500" aria-hidden="true" />
          <div className="flex flex-col leading-tight">
            <span className="text-[10px] font-bold uppercase tracking-wider text-muted">
              {vi ? 'Tọa độ đã bấm (Lat, Lon)' : 'Picked Coordinates (Lat, Lon)'}
            </span>
            <code className="select-all font-mono text-xs font-bold text-ink">
              {pickedCoord.lat.toFixed(6)}, {pickedCoord.lon.toFixed(6)}
            </code>
          </div>
          <button
            type="button"
            onClick={() => {
              const txt = `${pickedCoord.lat.toFixed(6)}, ${pickedCoord.lon.toFixed(6)}`
              void navigator.clipboard?.writeText(txt)
              setCoordCopied(true)
              window.setTimeout(() => setCoordCopied(false), 1800)
            }}
            className="inline-flex items-center gap-1 rounded-lg border border-line bg-paper px-2.5 py-1.5 font-semibold text-ink hover:bg-sheet"
          >
            {coordCopied ? <Check size={13} className="text-emerald-600" /> : <Copy size={13} />}
            <span>{coordCopied ? (vi ? 'Đã sao chép' : 'Copied') : (vi ? 'Sao chép' : 'Copy')}</span>
          </button>
          {onContributeAtPoint && (
            <button
              type="button"
              onClick={() => onContributeAtPoint(pickedCoord.lat, pickedCoord.lon)}
              className="inline-flex items-center gap-1 rounded-lg bg-plate px-2.5 py-1.5 font-bold text-plate-ink shadow hover:opacity-95"
            >
              <PlusCircle size={13} />
              <span>{vi ? 'Đóng góp POI tại đây' : 'Add POI here'}</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => setPickedCoord(null)}
            className="rounded-lg p-1 text-muted hover:bg-paper hover:text-ink"
            aria-label={vi ? 'Xóa ghim tọa độ' : 'Clear picked coordinate'}
          >
            <X size={14} />
          </button>
        </div>
      )}

      {/* Top-left: Floating Search Bar + Quick Category Chips */}
      <div className="umap-overlay-tl">
        <div className="umap-search-box" ref={searchBoxRef}>
          <Search size={16} className="umap-search-icon" aria-hidden="true" />
          <input
            type="search"
            value={searchText}
            onFocus={() => setSearchFocused(true)}
            onChange={(e) => {
              setSearchText(e.target.value)
              setSearchFocused(true)
            }}
            placeholder={vi ? 'Tìm địa điểm, di sản, quán ăn hoặc không gian 3D...' : 'Search places, landmarks, food, or 3D spaces...'}
            aria-label={vi ? 'Tìm địa điểm trên bản đồ' : 'Search places on map'}
          />
          {searchText && (
            <button
              type="button"
              className="umap-icon-clear"
              aria-label={vi ? 'Xóa tìm kiếm' : 'Clear search'}
              onClick={() => setSearchText('')}
            >
              <X size={14} />
            </button>
          )}

          {searchFocused && searchText.trim().length > 0 && (
            <div className="umap-search-results" role="listbox">
              {filteredPois.length === 0 ? (
                <div className="umap-search-empty">
                  {vi ? 'Không tìm thấy địa điểm khớp.' : 'No matching places found.'}
                </div>
              ) : (
                filteredPois.slice(0, 7).map((poi) => (
                  <button
                    key={poi.id}
                    type="button"
                    className="umap-search-item"
                    onClick={() => handlePickPoi(poi, true)}
                  >
                    <MapPin size={14} className="shrink-0 text-accent" />
                    <div className="min-w-0 flex-1">
                      <strong>{poi.name}</strong>
                      <span>{poi.address || poi.district || 'TP. Hồ Chí Minh'}</span>
                    </div>
                    {poi.interiorScene && <span className="umap-badge-3d">3D</span>}
                  </button>
                ))
              )}
            </div>
          )}
        </div>

        <div className="umap-filter-strip" role="group" aria-label={vi ? 'Lọc nhanh địa điểm' : 'Quick place filters'}>
          {FILTER_CHIPS.map((chip) => (
            <button
              key={chip.id}
              type="button"
              className={`umap-filter-chip ${activeFilter === chip.id ? 'is-active' : ''}`}
              aria-pressed={activeFilter === chip.id}
              onClick={() => setActiveFilter(chip.id)}
            >
              {chip.id === 'interior3d' && <Sparkles size={13} aria-hidden="true" />}
              <span>{vi ? chip.vi : chip.en}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Top-right: Floating Layers Popover & Map Utility Controls */}
      <div className="umap-overlay-tr" ref={layersPopoverRef}>
        <button
          type="button"
          className={`umap-tool-btn ${layersOpen ? 'is-active' : ''}`}
          onClick={() => setLayersOpen((v) => !v)}
          aria-expanded={layersOpen}
          title={vi ? 'Lớp bản đồ & Nền Goong' : 'Map layers & Goong basemap'}
        >
          <Layers size={16} aria-hidden="true" />
          <span>{vi ? 'Lớp bản đồ' : 'Layers'}</span>
        </button>

        <button
          type="button"
          className={`umap-tool-btn ${userGps ? 'is-active' : ''}`}
          onClick={() => setGpsModalOpen(true)}
          title={vi ? 'Định vị vị trí của tôi' : 'My current location'}
        >
          <LocateFixed size={16} aria-hidden="true" />
          <span className="umap-hide-sm">{vi ? 'Vị trí tôi' : 'Locate'}</span>
        </button>

        <button
          type="button"
          className="umap-tool-btn"
          onClick={() => setResetTick((t) => t + 1)}
          title={vi ? 'Về trung tâm TP. Hồ Chí Minh' : 'Center on Saigon'}
        >
          <Compass size={16} aria-hidden="true" />
        </button>

        {layersOpen && (
          <div className="umap-layers-popover" role="dialog" aria-label={vi ? 'Cài đặt lớp bản đồ' : 'Map layer settings'}>
            <div className="umap-popover-section">
              <span className="umap-popover-label">{vi ? 'Nền bản đồ Goong' : 'Goong Basemap'}</span>
              <div className="umap-style-grid">
                {(
                  [
                    ['streets', vi ? 'Đường phố' : 'Streets'],
                    ['satellite', vi ? 'Vệ tinh' : 'Satellite'],
                    ['dark', vi ? 'Bản đồ tối' : 'Dark'],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    className={`umap-style-btn ${basemapStyle === key ? 'is-active' : ''}`}
                    onClick={() => onBasemapStyleChange(key)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            <div className="umap-popover-section">
              <span className="umap-popover-label">{vi ? 'Lớp dữ liệu đô thị' : 'Urban Overlays'}</span>
              <label className="umap-toggle-row">
                <input type="checkbox" checked={showFootprints} onChange={(e) => setShowFootprints(e.target.checked)} />
                <span>{vi ? 'Khối nhà 2.5D (Footprints)' : 'Building Footprints'}</span>
              </label>
              <label className="umap-toggle-row">
                <input type="checkbox" checked={showH3Overlay} onChange={(e) => setShowH3Overlay(e.target.checked)} />
                <span>{vi ? 'Mật độ địa điểm (Ô H3)' : 'Place Density (H3)'}</span>
              </label>
              {showH3Overlay && (
                <div className="umap-opacity-row">
                  <span>{vi ? 'Độ đậm:' : 'Opacity:'} {Math.round(h3Opacity * 100)}%</span>
                  <input
                    type="range"
                    min={0.1}
                    max={0.65}
                    step={0.05}
                    value={h3Opacity}
                    onChange={(e) => setH3Opacity(Number(e.target.value))}
                  />
                </div>
              )}
              <label className="umap-toggle-row">
                <input type="checkbox" checked={showWeather} onChange={(e) => setShowWeather(e.target.checked)} />
                <span>{vi ? 'Thời tiết & Ngập lụt' : 'Weather & Flood status'}</span>
              </label>
            </div>
          </div>
        )}
      </div>

      {/* Bottom-left: Compact Status Pill (POI count + Weather + Legend) */}
      <div className="umap-overlay-bl">
        <div className="umap-status-pill">
          <span>
            {loading
              ? vi ? 'Đang tải bản đồ...' : 'Loading map...'
              : vi
                ? `Hiển thị ${Math.min(filteredPois.length, 140)} / ${filteredPois.length} địa điểm`
                : `Showing ${Math.min(filteredPois.length, 140)} / ${filteredPois.length} places`}
          </span>
          {sceneError && (showH3Overlay || showFootprints) && (
            <span role="status">{vi ? 'Chưa tải được lớp H3 và công trình.' : 'H3 and building layers unavailable.'}</span>
          )}
          {showWeather && weatherText && (
            <>
              <span className="umap-dot-sep">·</span>
              <span className="umap-weather-inline">
                <CloudRain size={13} aria-hidden="true" />
                {weatherText}
              </span>
            </>
          )}
          {gpsNote && (
            <>
              <span className="umap-dot-sep">·</span>
              <span>{gpsNote}</span>
            </>
          )}
        </div>
      </div>

      {/* Floating Selected POI Detail Card (appears ONLY when a place is clicked) */}
      {selectedPoi && (
        <aside className="umap-poi-card" aria-label={selectedPoi.name}>
          <button
            type="button"
            className="umap-poi-close"
            onClick={() => setCardDismissedId(selectedPoi.id)}
            aria-label={vi ? 'Đóng thẻ địa điểm' : 'Close place card'}
          >
            <X size={16} />
          </button>

          {selectedPoi.coverUrl && (
            <div className="umap-poi-cover">
              <img src={selectedPoi.coverUrl} alt={selectedPoi.name} />
              {selectedPoi.interiorScene && (
                <span className="umap-poi-cover-badge">
                  <Box size={12} /> {vi ? 'Có 3D bên trong' : '3D Interior'}
                </span>
              )}
            </div>
          )}

          <div className="umap-poi-body">
            <div className="umap-poi-meta-row">
              <span className="plate umap-poi-cat" data-hue={categoryHue(selectedPoi.category)}>
                {selectedPoi.category}
              </span>
              {selectedPoi.district && <span className="umap-poi-district">{selectedPoi.district}</span>}
            </div>

            <h3>{selectedPoi.name}</h3>
            <p className="umap-poi-addr">
              <MapPin size={13} className="shrink-0 mt-0.5" />
              <span>{selectedPoi.address || (vi ? 'TP. Hồ Chí Minh' : 'Ho Chi Minh City')}</span>
            </p>

            {(selectedPoi.opening_hours || selectedPoi.min_price_vnd != null) && (
              <p className="umap-poi-facts">
                {selectedPoi.opening_hours && (
                  <span>
                    {vi ? 'Giờ mở cửa:' : 'Hours:'} <strong>{selectedPoi.opening_hours}</strong>
                  </span>
                )}
                {selectedPoi.min_price_vnd != null && (
                  <span>
                    {vi ? 'Giá từ:' : 'From:'} <strong>{selectedPoi.min_price_vnd.toLocaleString('vi-VN')} ₫</strong>
                  </span>
                )}
              </p>
            )}

            {selectedPoi.twin && selectedPoi.twin.entrances.length > 0 && (
              <div className="umap-entrances">
                <span className="umap-entrances-label">{vi ? 'Chọn lối vào ưu tiên:' : 'Preferred entrance:'}</span>
                <div className="umap-entrances-list">
                  {selectedPoi.twin.entrances.map((ent) => {
                    const active = selection.selectedEntranceId === ent.id || (!selection.selectedEntranceId && ent.is_primary)
                    return (
                      <button
                        key={ent.id}
                        type="button"
                        className={`umap-filter-chip ${active ? 'is-active' : ''}`}
                        onClick={() => selectEntrance(ent.id)}
                      >
                        <DoorOpen size={13} />
                        <span>{ent.label}</span>
                      </button>
                    )
                  })}
                </div>
              </div>
            )}

            <div className="umap-poi-actions">
              <button
                type="button"
                className="btn-plate btn-sm"
                onClick={() => onNavigateDirections(selectedPoi.id)}
              >
                <Navigation size={14} aria-hidden="true" />
                <span>{vi ? 'Chỉ đường tới đây' : 'Directions'}</span>
              </button>

              {selectedPoi.interiorScene && (
                <button
                  type="button"
                  className="btn-mark btn-sm"
                  onClick={() => setActiveInterior(selectedPoi.interiorScene)}
                >
                  <Box size={14} aria-hidden="true" />
                  <span>{vi ? 'Vào bên trong 3D' : 'Enter 3D Inside'}</span>
                </button>
              )}

              {!selectedPoi.interiorScene && selectedPoi.glbId && (
                <button
                  type="button"
                  className="btn-line btn-sm"
                  onClick={() => onOpenLandmark3D(selectedPoi.glbId!, selectedPoi.id)}
                >
                  <Box size={14} aria-hidden="true" />
                  <span>{vi ? 'Xem mô hình 3D' : 'View 3D model'}</span>
                </button>
              )}

              <Link className="btn-line btn-sm" to={`/places/${encodeURIComponent(selectedPoi.id)}`}>
                <ExternalLink size={14} aria-hidden="true" />
                <span>{vi ? 'Chi tiết' : 'Details'}</span>
              </Link>
            </div>
          </div>
        </aside>
      )}

      {/* GPS Consent Modal */}
      {gpsModalOpen && (
        <div role="dialog" aria-modal="true" aria-labelledby="umap-gps-title" className="twin-dialog">
          <div>
            <h2 id="umap-gps-title">{vi ? 'Dùng vị trí hiện tại?' : 'Use your current location?'}</h2>
            <p>
              {vi
                ? 'Trình duyệt đọc vị trí một lần để định vị bạn trên bản đồ. Vị trí không được lưu trữ.'
                : 'Your browser reads your position once to center the map. It is never stored.'}
            </p>
            <button type="button" autoFocus className="btn-plate" onClick={handleConfirmGps}>
              {vi ? 'Đồng ý' : 'Allow'}
            </button>
            <button type="button" className="btn-line" onClick={() => setGpsModalOpen(false)}>
              {vi ? 'Để sau' : 'Not now'}
            </button>
          </div>
        </div>
      )}

      {/* Fullscreen 3D Interior Walkthrough overlay */}
      {activeInterior && (
        <Walkthrough3D
          fullscreen
          url={activeInterior.modelUrl}
          title={vi ? activeInterior.titleVi : activeInterior.titleEn}
          sceneConfig={activeInterior}
          onClose={() => setActiveInterior(null)}
        />
      )}
    </div>
  )
}
