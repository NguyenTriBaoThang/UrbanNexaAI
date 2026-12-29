import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { GeoJSON, MapContainer, useMap } from 'react-leaflet'
import L, { type Layer, type PathOptions } from 'leaflet'
import type { Feature, FeatureCollection, Geometry } from 'geojson'
import { Box, Eye, EyeOff, Layers, MapPin, Navigation, RotateCcw, Search, Sparkles, X } from 'lucide-react'
import { api } from '../api/client'
import { GoongTileLayer, type GoongStyleKey } from '../components/map/GoongTileLayer'
import { Walkthrough3D } from '../components/3d/Walkthrough3D'
import { getInteriorSceneByKey, type InteriorSceneConfig } from '../components/3d/interiorRegistry'
import { useTranslation } from '../i18n'
import 'leaflet/dist/leaflet.css'
import './vietnamMap.css'

interface ProvincePhoto {
  id: string
  landmark: string
  url: string
  is_cover: boolean
  license?: string
  author?: string
  source_url?: string
}

interface ProvincePoiCard {
  id: string
  name: string
  category: string
  district?: string | null
  address?: string | null
  latitude: number
  longitude: number
  cover_url?: string | null
  is_landmark: boolean
  verification_status: string
  has_interior_3d: boolean
  interior_scene_key?: string | null
  interior_title_vi?: string | null
}

interface ProvinceProperties {
  code: string
  name: string
  short_name: string
  unit_type: string
  region: string
  is_merged: boolean
  merged_from: string[]
  merged_label: string
  ward_count: number
  area_km2: number
  population: number
  density_per_km2: number
  bbox: [number, number, number, number]
  centroid: [number, number]
  summary: string
  cover_photo?: string | null
  photos: ProvincePhoto[]
  poi_count?: number
  interior_3d_count?: number
  featured_pois?: ProvincePoiCard[]
}

type ProvinceFeature = Feature<Geometry, ProvinceProperties>
interface Vietnam34Response extends FeatureCollection<Geometry, ProvinceProperties> {
  boundary_version?: string
  resolution_ref?: string
  province_count?: number
  total_pois_mapped?: number
  total_interior_3d_pois?: number
}

type ColorMode = 'merger' | 'region' | 'poi'

const VIETNAM_CENTER: [number, number] = [16.05, 106.55]
const VIETNAM_ZOOM = 5.4

function regionColor(region: string): string {
  if (region === 'Bắc Bộ') return '#2563eb'
  if (region === 'Trung Bộ') return '#d97706'
  return '#15803d'
}

function poiDensityColor(poiCount: number, interiorCount: number): string {
  if (interiorCount > 0 && poiCount >= 50) return '#0f766e'
  if (interiorCount > 0) return '#0284c7'
  if (poiCount > 0) return '#16a34a'
  return '#94a3b8'
}

function MapFlyController({
  targetBbox,
  resetTick,
}: {
  targetBbox: [number, number, number, number] | null
  resetTick: number
}) {
  const map = useMap()

  useEffect(() => {
    if (!targetBbox) return
    const [minLat, minLon, maxLat, maxLon] = targetBbox
    map.flyToBounds(
      [
        [minLat, minLon],
        [maxLat, maxLon],
      ],
      { padding: [36, 36], duration: 0.75, maxZoom: 10 },
    )
  }, [map, targetBbox])

  useEffect(() => {
    if (resetTick === 0) return
    map.flyTo(VIETNAM_CENTER, VIETNAM_ZOOM, { duration: 0.75 })
  }, [map, resetTick])

  return null
}

export interface Vietnam34MapPageProps {
  embedded?: boolean
  onNavigateDirections?: (poiId: string) => void
}

export function Vietnam34MapPage({ embedded = false, onNavigateDirections }: Vietnam34MapPageProps = {}) {
  const { locale } = useTranslation()
  const isVi = locale === 'vi'

  const [dataset, setDataset] = useState<Vietnam34Response | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [regionFilter, setRegionFilter] = useState<'all' | 'Bắc Bộ' | 'Trung Bộ' | 'Nam Bộ'>('all')
  const [colorMode, setColorMode] = useState<ColorMode>('merger')
  const [showBoundaries, setShowBoundaries] = useState(true)
  const [mapStyle, setMapStyle] = useState<GoongStyleKey>('streets')
  const [selectedCode, setSelectedCode] = useState<string>('91') // Default to An Giang (Phu Quoc) or HCMC
  const [activePhotoIdx, setActivePhotoIdx] = useState(0)
  const [provincePois, setProvincePois] = useState<ProvincePoiCard[]>([])
  const [poisLoading, setPoisLoading] = useState(false)
  const [activeInterior, setActiveInterior] = useState<InteriorSceneConfig | null>(null)
  const [flyBbox, setFlyBbox] = useState<[number, number, number, number] | null>(null)
  const [resetTick, setResetTick] = useState(0)

  const hoveredCodeRef = useRef<string | null>(null)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    api
      .get<Vietnam34Response>('/boundaries/vietnam-34')
      .then((res) => {
        if (active) setDataset(res.data)
      })
      .catch(async () => {
        // Fallback to static web GeoJSON if API endpoint is unavailable
        try {
          const resp = await fetch('/data/vn_34_provinces_2025.geojson')
          if (!resp.ok) throw new Error('Failed')
          const data = (await resp.json()) as Vietnam34Response
          if (active) setDataset(data)
        } catch {
          if (active) {
            setError(isVi ? 'Không tải được dữ liệu ranh giới 34 tỉnh/thành.' : 'Unable to load Vietnam 34-province GeoJSON.')
          }
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [isVi])

  const features = useMemo(() => dataset?.features ?? [], [dataset])

  const filteredFeatures = useMemo(() => {
    const q = query.trim().toLocaleLowerCase('vi')
    return features.filter((f) => {
      const p = f.properties
      if (regionFilter !== 'all' && p.region !== regionFilter) return false
      if (!q) return true
      const hay = `${p.code} ${p.name} ${p.short_name} ${p.merged_label} ${p.region} ${p.photos.map((ph) => ph.landmark).join(' ')}`.toLocaleLowerCase('vi')
      return hay.includes(q)
    })
  }, [features, query, regionFilter])

  const selectedFeature = useMemo<ProvinceFeature | null>(() => {
    if (!features.length) return null
    return features.find((f) => f.properties.code === selectedCode) ?? features[0]
  }, [features, selectedCode])

  const handleSelectProvince = useCallback((feat: ProvinceFeature, shouldFly = true) => {
    setSelectedCode(feat.properties.code)
    setActivePhotoIdx(0)
    if (shouldFly && feat.properties.bbox) {
      setFlyBbox([...feat.properties.bbox])
    }
  }, [])

  // Fetch POIs inside the currently selected province
  useEffect(() => {
    if (!selectedFeature) return
    const code = selectedFeature.properties.code
    let active = true
    setPoisLoading(true)
    api
      .get<{ items: ProvincePoiCard[] }>(`/boundaries/vietnam-34/${encodeURIComponent(code)}/pois`, {
        params: { limit: 18 },
      })
      .then((res) => {
        if (active) setProvincePois(res.data.items ?? [])
      })
      .catch(() => {
        if (active) setProvincePois(selectedFeature.properties.featured_pois ?? [])
      })
      .finally(() => {
        if (active) setPoisLoading(false)
      })
    return () => {
      active = false
    }
  }, [selectedFeature])

  const styleFeature = useCallback(
    (feature?: Feature<Geometry, ProvinceProperties>): PathOptions => {
      const p = feature?.properties
      if (!p) return {}
      const isSelected = p.code === selectedCode
      const isHovered = hoveredCodeRef.current === p.code

      let fillColor = '#155d4e'
      if (colorMode === 'merger') {
        fillColor = p.is_merged ? '#0f766e' : '#b45309'
      } else if (colorMode === 'region') {
        fillColor = regionColor(p.region)
      } else {
        fillColor = poiDensityColor(p.poi_count ?? 0, p.interior_3d_count ?? 0)
      }

      return {
        color: isSelected ? '#111827' : isHovered ? '#0f172a' : '#ffffff',
        weight: isSelected ? 2.8 : isHovered ? 2.0 : 1.1,
        fillColor,
        fillOpacity: isSelected ? 0.62 : isHovered ? 0.52 : 0.34,
      }
    },
    [selectedCode, colorMode],
  )

  const onEachFeature = useCallback(
    (feature: ProvinceFeature, layer: Layer) => {
      const p = feature.properties
      const mergeLine = p.is_merged
        ? `Hợp nhất: ${p.merged_label}`
        : 'Giữ nguyên địa giới 2025'
      const poiLine = (p.poi_count ?? 0) > 0
        ? ` · ${p.poi_count} POI${(p.interior_3d_count ?? 0) > 0 ? ` (${p.interior_3d_count} có 3D bên trong)` : ''}`
        : ''

      layer.bindTooltip(
        `<div style="font-size:12px;line-height:1.35">
          <strong>${p.name}</strong> <span style="opacity:.7">(${p.code})</span><br/>
          <span>${mergeLine}</span><br/>
          <span style="opacity:.8">${p.area_km2.toLocaleString('vi-VN')} km² · ${p.ward_count} xã/phường${poiLine}</span>
        </div>`,
        { sticky: true, direction: 'top', offset: [0, -6] },
      )

      layer.on({
        mouseover: (e) => {
          hoveredCodeRef.current = p.code
          const target = e.target as L.Path
          target.setStyle({ weight: 2.2, fillOpacity: 0.55, color: '#0f172a' })
        },
        mouseout: (e) => {
          hoveredCodeRef.current = null
          const target = e.target as L.Path
          target.setStyle(styleFeature(feature))
        },
        click: () => {
          handleSelectProvince(feature, true)
        },
      })
    },
    [handleSelectProvince, styleFeature],
  )

  const mergedCount = useMemo(() => features.filter((f) => f.properties.is_merged).length, [features])
  const keptCount = features.length - mergedCount
  const selProps = selectedFeature?.properties ?? null
  const activePhoto = selProps?.photos?.[activePhotoIdx] ?? selProps?.photos?.[0] ?? null

  const openInteriorByKey = (sceneKey?: string | null) => {
    const cfg = getInteriorSceneByKey(sceneKey)
    if (cfg) setActiveInterior(cfg)
  }

  return (
    <div className={embedded ? 'vn34-page vn34-embedded' : 'vn34-page'}>
      {!embedded && (
      <header className="vn34-head">
        <div>
          <h1>
            {isVi
              ? 'Bản đồ 34 Tỉnh, Thành phố Việt Nam (Sau Sáp Nhập 2025)'
              : 'Vietnam 34 Provinces & Cities Map (Post-2025 Merger)'}
          </h1>
          <p>
            {isVi
              ? 'Ranh giới địa chính 34 đơn vị hành chính cấp tỉnh theo Nghị quyết 202/2025/QH15 phủ trên nền Goong Vector Map, gắn bộ 170 ảnh địa danh mở và các POI hỗ trợ xem không gian 3D bên trong.'
              : 'Post-2025 34-province administrative GeoJSON overlay on Goong Vector Map, paired with 170 open-license landmark photos and live POIs with 3D interior walkthroughs.'}
          </p>
        </div>

        <div className="vn34-kpi-row">
          <div className="vn34-kpi">
            <strong>{features.length || 34}</strong>
            <span>{isVi ? 'Tỉnh / TP trực thuộc TW' : 'Provinces & Cities'}</span>
          </div>
          <div className="vn34-kpi">
            <strong>{mergedCount || 23} / {keptCount || 11}</strong>
            <span>{isVi ? 'Hợp nhất / Giữ nguyên' : 'Merged / Unchanged'}</span>
          </div>
          <div className="vn34-kpi">
            <strong>170</strong>
            <span>{isVi ? 'Ảnh địa danh (5/tỉnh)' : 'Landmark photos'}</span>
          </div>
          <div className="vn34-kpi">
            <strong>{dataset?.total_interior_3d_pois ?? 3}</strong>
            <span>{isVi ? 'POI có 3D bên trong' : '3D Interior POIs'}</span>
          </div>
        </div>
      </header>
      )}

      {/* Toolbar: Search + Region + Coloring + Goong Style + Boundary Toggle */}
      <div className="vn34-toolbar">
        <label className="vn34-search">
          <Search size={16} aria-hidden="true" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={
              isVi
                ? 'Tìm tên tỉnh mới hoặc tỉnh cũ (vd: Phú Quốc, Kiên Giang, Bình Dương, Quảng Nam, Hà Giang)...'
                : 'Search new or pre-merger province name (e.g. Kien Giang, Binh Duong, Quang Nam)...'
            }
          />
          {query && (
            <button type="button" onClick={() => setQuery('')} aria-label="Xóa tìm kiếm" style={{ border: 'none', background: 'none', cursor: 'pointer', color: 'inherit' }}>
              <X size={15} />
            </button>
          )}
        </label>

        <div className="vn34-pill-group" role="group" aria-label="Chế độ tô màu">
          <button type="button" className={`vn34-pill ${colorMode === 'merger' ? 'active' : ''}`} onClick={() => setColorMode('merger')}>
            <Layers size={13} className="inline mr-1" />
            {isVi ? 'Trạng thái sáp nhập' : 'Merger status'}
          </button>
          <button type="button" className={`vn34-pill ${colorMode === 'region' ? 'active' : ''}`} onClick={() => setColorMode('region')}>
            {isVi ? '3 Miền' : '3 Regions'}
          </button>
          <button type="button" className={`vn34-pill ${colorMode === 'poi' ? 'active' : ''}`} onClick={() => setColorMode('poi')}>
            {isVi ? 'Mật độ POI & 3D' : 'POI & 3D'}
          </button>
        </div>

        <div className="vn34-pill-group">
          <button
            type="button"
            className={`vn34-pill ${showBoundaries ? 'active' : ''}`}
            onClick={() => setShowBoundaries((v) => !v)}
          >
            {showBoundaries ? <Eye size={13} className="inline mr-1" /> : <EyeOff size={13} className="inline mr-1" />}
            {isVi ? 'Ranh giới 34 tỉnh' : '34-province layer'}
          </button>
          <button
            type="button"
            className="vn34-pill"
            onClick={() => setMapStyle((s) => (s === 'streets' ? 'satellite' : s === 'satellite' ? 'highlight' : 'streets'))}
          >
            Goong: {mapStyle === 'streets' ? 'Đường phố' : mapStyle === 'satellite' ? 'Vệ tinh' : 'Tối giản'}
          </button>
          <button
            type="button"
            className="vn34-pill"
            onClick={() => {
              setFlyBbox(null)
              setResetTick((t) => t + 1)
            }}
          >
            <RotateCcw size={13} className="inline mr-1" />
            {isVi ? 'Toàn Việt Nam' : 'Full Vietnam'}
          </button>
        </div>
      </div>

      {/* Quick jump pills for 3D Interior highlight provinces */}
      <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
        <span className="font-semibold text-muted">{isVi ? 'Nhảy nhanh tới tỉnh có 3D bên trong:' : 'Jump to 3D interior provinces:'}</span>
        {(['91', '79', '48', '01'] as const).map((code) => {
          const f = features.find((item) => item.properties.code === code)
          if (!f) return null
          return (
            <button
              key={code}
              type="button"
              className={`vn34-pill ${selectedCode === code ? 'active' : ''}`}
              onClick={() => handleSelectProvince(f, true)}
            >
              {f.properties.short_name}
              {(f.properties.interior_3d_count ?? 0) > 0 && ` · ${f.properties.interior_3d_count} 3D`}
            </button>
          )
        })}
      </div>

      {error && <div className="inline-alert-3d mb-4">{error}</div>}

      <div className="vn34-workspace">
        {/* Left: Interactive Goong Map + 34-Province GeoJSON Polygons */}
        <div className="vn34-map-shell">
          <MapContainer
            center={VIETNAM_CENTER}
            zoom={VIETNAM_ZOOM}
            minZoom={4}
            maxZoom={18}
            scrollWheelZoom
          >
            <GoongTileLayer styleKey={mapStyle} />
            <MapFlyController targetBbox={flyBbox} resetTick={resetTick} />
            {showBoundaries && filteredFeatures.length > 0 && (
              <GeoJSON
                key={`${colorMode}-${selectedCode}-${regionFilter}-${query}`}
                data={{ type: 'FeatureCollection', features: filteredFeatures } as FeatureCollection}
                style={(feat) => styleFeature(feat as ProvinceFeature)}
                onEachFeature={(feat, layer) => onEachFeature(feat as ProvinceFeature, layer)}
              />
            )}
          </MapContainer>

          <div className="vn34-legend">
            <div className="vn34-legend-title">
              {colorMode === 'merger'
                ? 'Sắp xếp ĐVHC 2025 (NQ 202/2025/QH15)'
                : colorMode === 'region'
                  ? 'Phân vùng địa lý'
                  : 'Mật độ POI & Không gian 3D'}
            </div>
            {colorMode === 'merger' && (
              <>
                <div className="vn34-legend-row"><span className="vn34-swatch" style={{ background: '#0f766e' }} /> 23 Tỉnh/TP hợp nhất mới</div>
                <div className="vn34-legend-row"><span className="vn34-swatch" style={{ background: '#b45309' }} /> 11 Tỉnh/TP giữ nguyên địa giới</div>
              </>
            )}
            {colorMode === 'region' && (
              <>
                <div className="vn34-legend-row"><span className="vn34-swatch" style={{ background: '#2563eb' }} /> Bắc Bộ (15 đơn vị)</div>
                <div className="vn34-legend-row"><span className="vn34-swatch" style={{ background: '#d97706' }} /> Trung Bộ (11 đơn vị)</div>
                <div className="vn34-legend-row"><span className="vn34-swatch" style={{ background: '#15803d' }} /> Nam Bộ (8 đơn vị)</div>
              </>
            )}
            {colorMode === 'poi' && (
              <>
                <div className="vn34-legend-row"><span className="vn34-swatch" style={{ background: '#0f766e' }} /> Nhiều POI + Không gian 3D</div>
                <div className="vn34-legend-row"><span className="vn34-swatch" style={{ background: '#0284c7' }} /> Có POI không gian 3D bên trong</div>
                <div className="vn34-legend-row"><span className="vn34-swatch" style={{ background: '#16a34a' }} /> Đã có POI thực tế</div>
                <div className="vn34-legend-row"><span className="vn34-swatch" style={{ background: '#94a3b8' }} /> Chưa nạp POI (có sẵn 5 ảnh địa danh)</div>
              </>
            )}
          </div>
        </div>

        {/* Right: Selected Province Dossier + 5 Landmark Photos + POIs & 3D Interiors */}
        <aside className="vn34-panel">
          {loading || !selProps ? (
            <div className="p-4 text-sm text-muted">
              {isVi ? 'Đang tải dữ liệu ranh giới 34 tỉnh thành...' : 'Loading 34-province dataset...'}
            </div>
          ) : (
            <>
              <div>
                <div className="vn34-badge-row mb-2">
                  <span className="vn34-badge">Mã {selProps.code}</span>
                  <span className="vn34-badge">{selProps.unit_type}</span>
                  <span className="vn34-badge">{selProps.region}</span>
                  <span className={`vn34-badge ${selProps.is_merged ? 'vn34-badge-merged' : ''}`}>
                    {selProps.is_merged ? 'Hợp nhất 2025' : 'Giữ nguyên 2025'}
                  </span>
                </div>
                <h2>{selProps.name}</h2>
              </div>

              <div className="vn34-merge-box">
                <strong>{selProps.is_merged ? 'Cấu thành sau sáp nhập:' : 'Địa giới hành chính:'}</strong>{' '}
                {selProps.is_merged
                  ? selProps.merged_from.join(' + ')
                  : 'Giữ nguyên địa giới cấp tỉnh theo Nghị quyết 202/2025/QH15.'}
              </div>

              <div className="vn34-stats-grid">
                <div className="vn34-stat-card">
                  <strong>{selProps.area_km2.toLocaleString('vi-VN')} km²</strong>
                  <span>Diện tích tự nhiên</span>
                </div>
                <div className="vn34-stat-card">
                  <strong>{selProps.population.toLocaleString('vi-VN')}</strong>
                  <span>Dân số ({selProps.density_per_km2} người/km²)</span>
                </div>
                <div className="vn34-stat-card">
                  <strong>{selProps.ward_count}</strong>
                  <span>Xã / Phường / Đặc khu</span>
                </div>
                <div className="vn34-stat-card">
                  <strong>{selProps.poi_count ?? provincePois.length}</strong>
                  <span>
                    POI trên UrbanNexaAI
                    {(selProps.interior_3d_count ?? 0) > 0 ? ` · ${selProps.interior_3d_count} có 3D` : ''}
                  </span>
                </div>
              </div>

              <p className="m-0 text-sm leading-relaxed text-muted">{selProps.summary}</p>

              {/* 5 Famous Landmark Photos from Anh_34_Tinh_Thanh */}
              {selProps.photos.length > 0 && activePhoto && (
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="m-0 text-sm font-bold text-ink">
                      <Sparkles size={14} className="inline mr-1" />
                      5 Địa danh tiêu biểu ({selProps.short_name})
                    </h3>
                    <span className="text-xs text-muted">{activePhoto.id}</span>
                  </div>
                  <div className="vn34-gallery-main">
                    <img src={activePhoto.url} alt={activePhoto.landmark} />
                    <div className="vn34-gallery-cap">
                      <strong>{activePhoto.landmark}</strong>
                      <span className="text-muted">
                        {activePhoto.license || 'Open License'}
                        {activePhoto.author ? ` · ${activePhoto.author}` : ''}
                      </span>
                    </div>
                  </div>
                  <div className="vn34-thumbs">
                    {selProps.photos.map((ph, idx) => (
                      <button
                        key={ph.id}
                        type="button"
                        className={`vn34-thumb ${idx === activePhotoIdx ? 'active' : ''}`}
                        onClick={() => setActivePhotoIdx(idx)}
                        title={ph.landmark}
                      >
                        <img src={ph.url} alt={ph.landmark} loading="lazy" />
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Live POIs & 3D Interiors in selected province */}
              <div>
                <h3 className="mb-2 mt-0 text-sm font-bold text-ink">
                  <MapPin size={14} className="inline mr-1" />
                  Địa điểm (POI) & Không gian 3D trong tỉnh
                </h3>
                {poisLoading ? (
                  <p className="text-xs text-muted">Đang tải danh sách địa điểm...</p>
                ) : provincePois.length === 0 ? (
                  <div className="rounded-xl border border-line bg-paper p-3 text-xs text-muted">
                    Tỉnh này hiện chưa nạp POI chi tiết vào SQLite local (bạn có thể xem 5 địa danh nổi tiếng ở trên hoặc chuyển sang <strong>An Giang (Phú Quốc)</strong> / <strong>TP. Hồ Chí Minh</strong> để trải nghiệm không gian 3D bên trong).
                  </div>
                ) : (
                  <div className="vn34-poi-list">
                    {provincePois.slice(0, 8).map((poi) => (
                      <div key={poi.id} className="vn34-poi-item">
                        {poi.cover_url ? (
                          <img src={poi.cover_url} alt={poi.name} loading="lazy" />
                        ) : (
                          <div className="flex h-[54px] w-[60px] shrink-0 items-center justify-center rounded-lg border border-line bg-sheet text-muted">
                            <MapPin size={18} />
                          </div>
                        )}
                        <div className="vn34-poi-body">
                          <Link className="vn34-poi-name" to={`/places/${encodeURIComponent(poi.id)}`}>
                            {poi.name}
                          </Link>
                          <div className="vn34-poi-sub">{poi.address || poi.district}</div>
                          <div className="vn34-poi-actions">
                            {poi.has_interior_3d && (
                              <button
                                type="button"
                                className="vn34-pill active"
                                style={{ padding: '3px 9px', fontSize: '0.72rem' }}
                                onClick={() => openInteriorByKey(poi.interior_scene_key)}
                              >
                                <Box size={12} className="inline mr-1" />
                                Xem 3D bên trong
                              </button>
                            )}
                            {onNavigateDirections && (
                              <button
                                type="button"
                                className="vn34-pill"
                                style={{ padding: '3px 9px', fontSize: '0.72rem' }}
                                onClick={() => onNavigateDirections(poi.id)}
                              >
                                <Navigation size={11} className="inline mr-1" />
                                {isVi ? 'Chỉ đường' : 'Directions'}
                              </button>
                            )}
                            <Link
                              to={`/places/${encodeURIComponent(poi.id)}`}
                              className="vn34-pill"
                              style={{ padding: '3px 9px', fontSize: '0.72rem', textDecoration: 'none' }}
                            >
                              Chi tiết POI
                            </Link>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </aside>
      </div>

      {/* Directory Grid of all 34 Provinces */}
      <section className="vn34-directory">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="m-0 text-lg font-bold">
            Danh bạ 34 Tỉnh / Thành phố sau sáp nhập ({filteredFeatures.length})
          </h2>
          <div className="vn34-pill-group">
            {(['all', 'Bắc Bộ', 'Trung Bộ', 'Nam Bộ'] as const).map((reg) => (
              <button
                key={reg}
                type="button"
                className={`vn34-pill ${regionFilter === reg ? 'active' : ''}`}
                onClick={() => setRegionFilter(reg)}
              >
                {reg === 'all' ? 'Tất cả (34)' : reg}
              </button>
            ))}
          </div>
        </div>

        <div className="vn34-directory-grid">
          {filteredFeatures.map((feat) => {
            const p = feat.properties
            return (
              <button
                key={p.code}
                type="button"
                className={`vn34-dir-card ${selectedCode === p.code ? 'active' : ''}`}
                onClick={() => handleSelectProvince(feat, true)}
              >
                {p.cover_photo ? (
                  <img src={p.cover_photo} alt={p.name} loading="lazy" />
                ) : (
                  <div className="flex h-[44px] w-[52px] shrink-0 items-center justify-center rounded-lg bg-paper text-xs font-bold">
                    {p.code}
                  </div>
                )}
                <div className="vn34-dir-meta">
                  <strong>{p.short_name}</strong>
                  <span>{p.is_merged ? p.merged_label : 'Giữ nguyên 2025'}</span>
                  <span>
                    {p.area_km2.toLocaleString('vi-VN')} km²
                    {(p.interior_3d_count ?? 0) > 0 ? ` · ${p.interior_3d_count} 3D bên trong` : ''}
                  </span>
                </div>
              </button>
            )
          })}
        </div>
      </section>

      {activeInterior && (
        <Walkthrough3D
          fullscreen
          url={activeInterior.modelUrl}
          title={isVi ? activeInterior.titleVi : activeInterior.titleEn}
          sceneConfig={activeInterior}
          onClose={() => setActiveInterior(null)}
        />
      )}
    </div>
  )
}
