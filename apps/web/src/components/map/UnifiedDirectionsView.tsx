import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { MapContainer, Marker, Polyline, Popup, useMap } from 'react-leaflet'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import {
  ArrowUpDown,
  Bike,
  Car,
  ChevronLeft,
  ChevronRight,
  Footprints,
  LocateFixed,
  LogIn,
  Navigation,
  SlidersHorizontal,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import {
  apiErrorMessage,
  computeRoutingInsertionCost,
  evaluateRoutingDepartures,
  getDetailedRoute,
  getPOIs,
  getRoutingCapabilities,
  getRoutingContext,
  searchRoutingCorridor,
  selectPoiEntrance,
} from '../../api/client'
import { useAuth } from '../../auth'
import { areaLabel } from '../../categories'
import { useTranslation } from '../../i18n'
import {
  buildPlannerHref,
  filterSelectableModes,
  formatDistanceMeters,
  formatDurationSeconds,
  leafletPositionsFromRoute,
  type SupportedUiMode,
} from '../trip/directions'
import { GoongTileLayer, type GoongStyleKey } from './GoongTileLayer'
import type { POI, RoutingCapabilities } from '../../types'

const SAIGON_CENTER: [number, number] = [10.7769, 106.7009]

function FitBounds({ positions }: { positions: [number, number][] }) {
  const map = useMap()
  useEffect(() => {
    if (positions.length >= 2) {
      map.fitBounds(L.latLngBounds(positions), { padding: [48, 48], maxZoom: 16 })
    } else if (positions.length === 1) {
      map.setView(positions[0], 15)
    }
  }, [map, positions])
  return null
}

const MODE_META: Record<SupportedUiMode, { vi: string; en: string; Icon: typeof Bike }> = {
  walking: { vi: 'Đi bộ', en: 'Walking', Icon: Footprints },
  motorcycle: { vi: 'Xe máy', en: 'Motorbike', Icon: Bike },
  car: { vi: 'Ô tô', en: 'Car', Icon: Car },
}

function defaultDepartureLocal(): string {
  const now = new Date(Date.now() + 10 * 60_000)
  const tzOffsetMs = 7 * 60 * 60_000
  return new Date(now.getTime() + tzOffsetMs).toISOString().slice(0, 16)
}

interface UnifiedDirectionsViewProps {
  basemapStyle: GoongStyleKey
  initialOriginId?: string
  initialDestId?: string
  onOpenExplore2D?: () => void
}

export function UnifiedDirectionsView({
  basemapStyle,
  initialOriginId = '',
  initialDestId = '',
}: UnifiedDirectionsViewProps) {
  const { user } = useAuth()
  const { locale } = useTranslation()
  const isVi = locale === 'vi'
  const canRoute = Boolean(user && user.role === 'traveler')

  const [panelCollapsed, setPanelCollapsed] = useState(false)
  const [capabilities, setCapabilities] = useState<RoutingCapabilities | null>(null)
  const [pois, setPois] = useState<POI[]>([])
  const [originId, setOriginId] = useState(initialOriginId)
  const [destId, setDestId] = useState(initialDestId)
  const [candidateId, setCandidateId] = useState('')
  const [mode, setMode] = useState<SupportedUiMode>('motorcycle')
  const [departureLocal, setDepartureLocal] = useState(defaultDepartureLocal)
  const [requireWheelchair, setRequireWheelchair] = useState(false)
  const [gpsConsent, setGpsConsent] = useState(false)
  const [gpsCoords, setGpsCoords] = useState<[number, number] | null>(null)
  const [gpsNote, setGpsNote] = useState('')

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [detailed, setDetailed] = useState<Record<string, any> | null>(null)
  const [originEntrance, setOriginEntrance] = useState<Record<string, any> | null>(null)
  const [destEntrance, setDestEntrance] = useState<Record<string, any> | null>(null)
  const [contextSnap, setContextSnap] = useState<Record<string, any> | null>(null)

  const [corridorResult, setCorridorResult] = useState<Record<string, any> | null>(null)
  const [insertionResult, setInsertionResult] = useState<Record<string, any> | null>(null)
  const [windowsResult, setWindowsResult] = useState<Record<string, any> | null>(null)
  const [toolBusy, setToolBusy] = useState<string | null>(null)

  // Sync incoming destination when user clicks "Chỉ đường tới đây" from another tab
  useEffect(() => {
    if (initialDestId) {
      setDestId(initialDestId)
      setPanelCollapsed(false)
    }
  }, [initialDestId])

  useEffect(() => {
    if (initialOriginId) {
      setOriginId(initialOriginId)
    }
  }, [initialOriginId])

  const selectableModes = useMemo(
    () => filterSelectableModes(capabilities?.supported_modes),
    [capabilities?.supported_modes],
  )

  useEffect(() => {
    let active = true
    void getPOIs('citywide')
      .then((rows) => {
        if (!active) return
        setPois(rows)
        if (rows.length >= 2) {
          const validDest = initialDestId && rows.some((r) => r.id === initialDestId) ? initialDestId : ''
          const validOrigin = initialOriginId && rows.some((r) => r.id === initialOriginId) ? initialOriginId : ''
          const chosenDest = validDest || rows[1].id
          const chosenOrigin = validOrigin || (rows[0].id !== chosenDest ? rows[0].id : rows[1].id)
          setOriginId((prev) => (prev && rows.some((r) => r.id === prev) ? prev : chosenOrigin))
          setDestId((prev) => (prev && rows.some((r) => r.id === prev) ? prev : chosenDest))
          if (rows.length >= 3) {
            const third = rows.find((r) => r.id !== chosenOrigin && r.id !== chosenDest) ?? rows[2]
            setCandidateId((prev) => prev || third.id)
          }
        }
      })
      .catch(() => {
        if (active) setPois([])
      })

    if (canRoute) {
      void getRoutingCapabilities()
        .then((caps) => {
          if (!active) return
          setCapabilities(caps)
          const allowed = filterSelectableModes(caps.supported_modes)
          if (allowed.length && !allowed.includes(mode)) {
            setMode(allowed[0])
          }
        })
        .catch(() => {
          if (active) setCapabilities(null)
        })
    }

    return () => {
      active = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canRoute])

  const originPoi = useMemo(() => pois.find((p) => p.id === originId) ?? null, [pois, originId])
  const destPoi = useMemo(() => pois.find((p) => p.id === destId) ?? null, [pois, destId])
  const candidatePoi = useMemo(() => pois.find((p) => p.id === candidateId) ?? null, [pois, candidateId])

  const departureIso = useMemo(() => {
    if (!departureLocal) return new Date().toISOString()
    return `${departureLocal}:00+07:00`
  }, [departureLocal])

  const routePositions = useMemo(() => leafletPositionsFromRoute(detailed?.route), [detailed?.route])

  const mapCenter = useMemo<[number, number]>(() => {
    if (routePositions.length) return routePositions[0]
    if (gpsCoords) return gpsCoords
    if (originPoi) return [originPoi.latitude, originPoi.longitude]
    return SAIGON_CENTER
  }, [routePositions, gpsCoords, originPoi])

  const fitPoints = useMemo<[number, number][]>(() => {
    if (routePositions.length >= 2) return routePositions
    const pts: [number, number][] = []
    if (gpsCoords) pts.push(gpsCoords)
    else if (originPoi) pts.push([originPoi.latitude, originPoi.longitude])
    if (destPoi) pts.push([destPoi.latitude, destPoi.longitude])
    return pts
  }, [routePositions, gpsCoords, originPoi, destPoi])

  function swapOriginAndDest() {
    if (gpsCoords) setGpsCoords(null)
    setOriginId(destId)
    setDestId(originId)
  }

  function requestGpsPosition() {
    if (!gpsConsent) {
      setGpsNote(isVi ? 'Cần tick đồng ý dùng GPS tạm thời trước.' : 'Check GPS consent first.')
      return
    }
    if (!('geolocation' in navigator)) {
      setGpsNote(isVi ? 'Trình duyệt không hỗ trợ định vị GPS.' : 'Geolocation unavailable.')
      return
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setGpsCoords([pos.coords.latitude, pos.coords.longitude])
        setGpsNote(isVi ? 'Đã lấy vị trí tạm thời trên trình duyệt.' : 'Temporary browser location loaded.')
      },
      () => {
        setGpsNote(isVi ? 'Không lấy được GPS. Hãy chọn điểm đi thủ công.' : 'GPS denied. Pick origin manually.')
      },
      { enableHighAccuracy: false, timeout: 8000 },
    )
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!canRoute) return
    setError('')
    setDetailed(null)
    setCorridorResult(null)
    setInsertionResult(null)
    setWindowsResult(null)
    if ((!originPoi && !gpsCoords) || !destPoi) {
      setError(isVi ? 'Vui lòng chọn điểm đi và điểm đến.' : 'Please choose origin and destination.')
      return
    }
    setLoading(true)
    try {
      const originEntPromise =
        originPoi && !gpsCoords
          ? selectPoiEntrance({ poi_id: originPoi.id, mode, at_time: departureIso, require_wheelchair: requireWheelchair }).catch(() => null)
          : Promise.resolve(null)
      const destEntPromise = selectPoiEntrance({
        poi_id: destPoi.id,
        mode,
        at_time: departureIso,
        require_wheelchair: requireWheelchair,
      }).catch(() => null)
      const [oEnt, dEnt] = await Promise.all([originEntPromise, destEntPromise])
      setOriginEntrance(oEnt)
      setDestEntrance(dEnt)

      const originEp = gpsCoords
        ? { id: 'current-gps', latitude: gpsCoords[0], longitude: gpsCoords[1] }
        : oEnt?.entrance_id && oEnt?.latitude != null
          ? { id: originPoi!.id, entrance_id: oEnt.entrance_id, latitude: oEnt.latitude, longitude: oEnt.longitude }
          : { id: originPoi!.id, latitude: originPoi!.latitude, longitude: originPoi!.longitude }

      const destEp =
        dEnt?.entrance_id && dEnt?.latitude != null
          ? { id: destPoi.id, entrance_id: dEnt.entrance_id, latitude: dEnt.latitude, longitude: dEnt.longitude }
          : { id: destPoi.id, latitude: destPoi.latitude, longitude: destPoi.longitude }

      const res = await getDetailedRoute({
        origin: originEp,
        destination: destEp,
        mode,
        departure_at: departureIso,
        network_version: mode === 'walking' ? capabilities?.walking_network_version ?? null : null,
        require_wheelchair: requireWheelchair,
        include_maneuvers: true,
        include_context: true,
      })
      setDetailed(res)
      if (res?.context) setContextSnap(res.context)
      else if (originEp.latitude != null && originEp.longitude != null) {
        void getRoutingContext(originEp.latitude, originEp.longitude).then(setContextSnap).catch(() => undefined)
      }
    } catch (reason) {
      setError(apiErrorMessage(reason, locale))
    } finally {
      setLoading(false)
    }
  }

  async function runCorridor() {
    if (!canRoute || !originPoi || !destPoi) return
    setToolBusy('corridor')
    setError('')
    try {
      const res = await searchRoutingCorridor({
        origin: { id: originPoi.id, latitude: originPoi.latitude, longitude: originPoi.longitude },
        destination: { id: destPoi.id, latitude: destPoi.latitude, longitude: destPoi.longitude },
        mode,
        departure_at: departureIso,
        buffer_m: 450,
        max_candidates: 8,
        network_version: mode === 'walking' ? capabilities?.walking_network_version ?? null : null,
      })
      setCorridorResult(res)
    } catch (reason) {
      setError(apiErrorMessage(reason, locale))
    } finally {
      setToolBusy(null)
    }
  }

  async function runInsertion() {
    if (!canRoute || !originPoi || !destPoi || !candidatePoi) return
    setToolBusy('insertion')
    setError('')
    try {
      const res = await computeRoutingInsertionCost({
        from_point: { id: originPoi.id, latitude: originPoi.latitude, longitude: originPoi.longitude },
        to_point: { id: destPoi.id, latitude: destPoi.latitude, longitude: destPoi.longitude },
        candidate_poi: { id: candidatePoi.id, latitude: candidatePoi.latitude, longitude: candidatePoi.longitude },
        mode,
        departure_at: departureIso,
        visit_duration_sec: 1800,
        network_version: mode === 'walking' ? capabilities?.walking_network_version ?? null : null,
      })
      setInsertionResult(res)
    } catch (reason) {
      setError(apiErrorMessage(reason, locale))
    } finally {
      setToolBusy(null)
    }
  }

  async function runDepartureGrid() {
    if (!canRoute || !originPoi || !destPoi) return
    setToolBusy('windows')
    setError('')
    try {
      const startDate = new Date(departureIso)
      const endDate = new Date(startDate.getTime() + 2 * 3600_000)
      const res = await evaluateRoutingDepartures({
        mode,
        window_start: startDate.toISOString(),
        window_end: endDate.toISOString(),
        step_minutes: 30,
        max_departures: 6,
        network_version: mode === 'walking' ? capabilities?.walking_network_version ?? null : null,
        stops: [
          { id: originPoi.id, latitude: originPoi.latitude, longitude: originPoi.longitude, visit_duration_sec: 900 },
          { id: destPoi.id, latitude: destPoi.latitude, longitude: destPoi.longitude, visit_duration_sec: 1800 },
        ],
      })
      setWindowsResult(res)
    } catch (reason) {
      setError(apiErrorMessage(reason, locale))
    } finally {
      setToolBusy(null)
    }
  }

  const routeData = detailed?.route
  const warnings: string[] = Array.isArray(detailed?.warnings) ? detailed.warnings : []

  const entranceNote = (e: typeof originEntrance) =>
    e && (
      <small className="umap-entrance-hint">
        {e.used_poi_center_fallback
          ? isVi ? `Dùng tâm địa điểm (${e.warning})` : `Using place center (${e.warning})`
          : `${isVi ? 'Lối vào' : 'Entrance'}: ${e.label || e.entrance_id}`}
      </small>
    )

  const returnPath = `/map?tab=directions${destId ? `&dest=${encodeURIComponent(destId)}` : ''}`

  return (
    <div className="umap-canvas-wrap">
      <MapContainer center={mapCenter} zoom={14} className="umap-leaflet" zoomControl={false}>
        <GoongTileLayer styleKey={basemapStyle} />
        <FitBounds positions={fitPoints} />
        {originPoi && !gpsCoords && (
          <Marker position={[originPoi.latitude, originPoi.longitude]}>
            <Popup>{isVi ? `Điểm đi: ${originPoi.name}` : `Origin: ${originPoi.name}`}</Popup>
          </Marker>
        )}
        {gpsCoords && (
          <Marker position={gpsCoords}>
            <Popup>{isVi ? 'Vị trí GPS tạm thời' : 'Temporary GPS position'}</Popup>
          </Marker>
        )}
        {destPoi && (
          <Marker position={[destPoi.latitude, destPoi.longitude]}>
            <Popup>{isVi ? `Điểm đến: ${destPoi.name}` : `Destination: ${destPoi.name}`}</Popup>
          </Marker>
        )}
        {routePositions.length >= 2 && (
          <Polyline positions={routePositions} pathOptions={{ color: '#0f766e', weight: 5.5, opacity: 0.92 }} />
        )}
      </MapContainer>

      {/* Floating Left Directions Panel (collapsible) */}
      <aside className={`umap-dir-drawer ${panelCollapsed ? 'is-collapsed' : ''}`} aria-label={isVi ? 'Bảng tìm đường' : 'Directions panel'}>
        <button
          type="button"
          className="umap-dir-collapse"
          onClick={() => setPanelCollapsed((v) => !v)}
          aria-label={panelCollapsed ? (isVi ? 'Mở bảng chỉ đường' : 'Expand directions') : (isVi ? 'Thu gọn bảng chỉ đường' : 'Collapse directions')}
        >
          {panelCollapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
        </button>

        {!panelCollapsed && (
          <div className="umap-dir-scroll">
            <div className="umap-dir-head">
              <h2>
                <Navigation size={18} aria-hidden="true" />
                <span>{isVi ? 'Chỉ đường thông minh' : 'Smart Directions'}</span>
              </h2>
              <p>{isVi ? 'Định tuyến Goong theo cổng vào thực tế và điều kiện thời tiết.' : 'Goong entrance-aware routing with weather & traffic context.'}</p>
            </div>

            {!canRoute && (
              <div className="umap-dir-auth-card">
                <p>
                  {isVi
                    ? 'Đăng nhập tài khoản du khách để tính tuyến đường Goong chi tiết, gợi ý điểm ghé dọc tuyến và so sánh khung giờ xuất phát.'
                    : 'Sign in with a traveler account to calculate detailed Goong routes, corridor stops, and departure windows.'}
                </p>
                <Link className="btn-plate btn-sm" to="/login" state={{ from: returnPath }}>
                  <LogIn size={14} aria-hidden="true" />
                  <span>{isVi ? 'Đăng nhập để tìm đường' : 'Sign in for routing'}</span>
                </Link>
              </div>
            )}

            <form onSubmit={handleSubmit} className="umap-dir-form">
              <div className="umap-dir-pair">
                <div className="umap-field">
                  <label htmlFor="umap-origin">{isVi ? 'Điểm đi' : 'From'}</label>
                  <select id="umap-origin" value={originId} disabled={Boolean(gpsCoords)} onChange={(e) => setOriginId(e.target.value)}>
                    {pois.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} ({areaLabel(p.district) || 'TP.HCM'})
                      </option>
                    ))}
                  </select>
                  {entranceNote(originEntrance)}
                </div>

                <button
                  type="button"
                  className="umap-swap-btn"
                  onClick={swapOriginAndDest}
                  title={isVi ? 'Đổi điểm đi / điểm đến' : 'Swap origin & destination'}
                  aria-label={isVi ? 'Đổi điểm đi / điểm đến' : 'Swap origin & destination'}
                >
                  <ArrowUpDown size={15} />
                </button>

                <div className="umap-field">
                  <label htmlFor="umap-dest">{isVi ? 'Điểm đến' : 'To'}</label>
                  <select id="umap-dest" value={destId} onChange={(e) => setDestId(e.target.value)}>
                    {pois.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} ({areaLabel(p.district) || 'TP.HCM'})
                      </option>
                    ))}
                  </select>
                  {entranceNote(destEntrance)}
                </div>
              </div>

              <div className="umap-gps-row">
                <label className="umap-check-inline">
                  <input
                    type="checkbox"
                    checked={gpsConsent}
                    onChange={(e) => {
                      setGpsConsent(e.target.checked)
                      if (!e.target.checked) setGpsCoords(null)
                    }}
                  />
                  <span>{isVi ? 'Dùng GPS hiện tại (không lưu)' : 'Use temporary GPS'}</span>
                </label>
                {gpsCoords ? (
                  <button type="button" className="link-btn text-xs" onClick={() => setGpsCoords(null)}>
                    {isVi ? 'Bỏ GPS' : 'Clear GPS'}
                  </button>
                ) : (
                  <button type="button" className="link-btn text-xs" onClick={requestGpsPosition}>
                    <LocateFixed size={12} className="inline mr-1" />
                    {isVi ? 'Lấy vị trí tôi' : 'Locate me'}
                  </button>
                )}
              </div>
              {gpsNote && <small className="umap-entrance-hint">{gpsNote}</small>}

              <div className="umap-mode-pills" role="group" aria-label={isVi ? 'Phương tiện' : 'Travel mode'}>
                {(['walking', 'motorcycle', 'car'] as SupportedUiMode[]).map((m) => {
                  const enabled = !canRoute || selectableModes.length === 0 || selectableModes.includes(m)
                  const { Icon } = MODE_META[m]
                  return (
                    <button
                      key={m}
                      type="button"
                      className={`umap-mode-pill ${mode === m ? 'is-active' : ''}`}
                      disabled={canRoute && selectableModes.length > 0 && !enabled}
                      onClick={() => setMode(m)}
                    >
                      <Icon size={15} aria-hidden="true" />
                      <span>{isVi ? MODE_META[m].vi : MODE_META[m].en}</span>
                    </button>
                  )
                })}
              </div>

              <div className="umap-dir-meta-inputs">
                <div className="umap-field">
                  <label htmlFor="umap-depart">{isVi ? 'Giờ xuất phát (GMT+7)' : 'Departure (GMT+7)'}</label>
                  <input id="umap-depart" type="datetime-local" value={departureLocal} onChange={(e) => setDepartureLocal(e.target.value)} />
                </div>
                <label className="umap-check-inline">
                  <input type="checkbox" checked={requireWheelchair} onChange={(e) => setRequireWheelchair(e.target.checked)} />
                  <span>{isVi ? 'Ưu tiên lối đi xe lăn' : 'Wheelchair-accessible entrance'}</span>
                </label>
              </div>

              <button
                type="submit"
                className="btn-plate w-full justify-center"
                disabled={!canRoute || loading || (selectableModes.length === 0 && Boolean(capabilities))}
              >
                {loading ? (isVi ? 'Đang tính tuyến đường...' : 'Calculating route...') : isVi ? 'Tìm đường ngay' : 'Find route'}
              </button>

              {error && <div role="alert" className="form-alert-3d">{error}</div>}
            </form>

            {/* Route Result Summary */}
            {routeData && (
              <section className="umap-route-summary" aria-live="polite">
                <div className="umap-route-kpi">
                  <strong>{formatDurationSeconds(routeData.duration_sec)}</strong>
                  <span>{formatDistanceMeters(routeData.distance_m)}</span>
                </div>
                {(detailed.stale || warnings.length > 0) && (
                  <div className="form-alert-3d text-xs">
                    {detailed.stale && <div>{isVi ? 'Dữ liệu đường đã cũ, nên tính lại.' : 'Network data stale.'}</div>}
                    {warnings.map((w) => <div key={w}>{w}</div>)}
                  </div>
                )}
                {Array.isArray(detailed.maneuvers) && detailed.maneuvers.length > 0 && (
                  <details className="umap-accordion">
                    <summary>{isVi ? `Hướng dẫn từng ngã rẽ (${detailed.maneuvers.length})` : `Turn-by-turn (${detailed.maneuvers.length})`}</summary>
                    <ol className="umap-maneuver-list">
                      {detailed.maneuvers.map((step: any, idx: number) => (
                        <li key={idx}>
                          <span>{step.instruction}</span>
                          <small>{formatDistanceMeters(step.distance_m)} · {formatDurationSeconds(step.duration_sec)}</small>
                        </li>
                      ))}
                    </ol>
                  </details>
                )}
                {contextSnap && (
                  <p className="umap-route-footnote">
                    {isVi ? 'Thời tiết' : 'Weather'}: {contextSnap.weather?.temperature_c != null ? `${contextSnap.weather.temperature_c}°C` : contextSnap.status} ·{' '}
                    {isVi ? 'Ngập' : 'Flood'}: {contextSnap.flood?.risk_state ?? (isVi ? 'chưa rõ' : 'unknown')}
                  </p>
                )}
              </section>
            )}

            {/* Collapsible Advanced Routing Tools */}
            {canRoute && (
              <details className="umap-accordion umap-adv-tools">
                <summary>
                  <SlidersHorizontal size={14} className="inline mr-1" />
                  {isVi ? 'Công cụ nâng cao (Ghé thêm, So sánh giờ đi)' : 'Advanced tools (Detour, Departure grid)'}
                </summary>
                <div className="umap-adv-body">
                  <div className="umap-field">
                    <label htmlFor="umap-cand">{isVi ? 'Điểm muốn ghé thêm' : 'Extra candidate stop'}</label>
                    <select id="umap-cand" value={candidateId} onChange={(e) => setCandidateId(e.target.value)}>
                      {pois.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </select>
                  </div>
                  <div className="umap-adv-btns">
                    <button type="button" className="btn-line btn-sm" disabled={Boolean(toolBusy)} onClick={() => void runInsertion()}>
                      {toolBusy === 'insertion' ? '...' : isVi ? 'Tính độ trễ khi ghé' : 'Detour cost'}
                    </button>
                    <button type="button" className="btn-line btn-sm" disabled={Boolean(toolBusy)} onClick={() => void runCorridor()}>
                      {toolBusy === 'corridor' ? '...' : isVi ? 'Gợi ý dọc tuyến' : 'Corridor stops'}
                    </button>
                    <button type="button" className="btn-line btn-sm" disabled={Boolean(toolBusy)} onClick={() => void runDepartureGrid()}>
                      {toolBusy === 'windows' ? '...' : isVi ? 'So sánh giờ đi' : 'Departure grid'}
                    </button>
                  </div>

                  {insertionResult && (
                    <div className="umap-tool-result">
                      <strong>{isVi ? 'Ghé thêm điểm:' : 'Detour impact:'}</strong>{' '}
                      +{formatDurationSeconds(insertionResult.delta_travel_sec)} ({isVi ? 'tổng trễ' : 'total'}{' '}
                      {formatDurationSeconds(insertionResult.total_impact_sec)})
                    </div>
                  )}

                  {corridorResult && (
                    <div className="umap-tool-result">
                      <strong>{isVi ? 'Điểm dọc tuyến:' : 'Along corridor:'}</strong>
                      {(corridorResult.candidates ?? []).length === 0 ? (
                        <p className="m-0">{isVi ? 'Không có điểm nào gần tuyến.' : 'No nearby stops.'}</p>
                      ) : (
                        <ul className="umap-corridor-list">
                          {corridorResult.candidates.map((c: any) => (
                            <li key={c.poi_id}>
                              <Link to={`/places/${encodeURIComponent(c.poi_id)}`}>{c.name}</Link>
                              <span>+{formatDurationSeconds(c.detour_duration_sec)}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}

                  {windowsResult && (
                    <div className="umap-tool-result">
                      <strong>{isVi ? 'Khung giờ khởi hành:' : 'Departure windows:'}</strong>
                      <ul className="umap-corridor-list">
                        {(windowsResult.candidates ?? []).map((w: any) => (
                          <li key={w.departure_at}>
                            <strong>{String(w.departure_at).slice(11, 16)}</strong>
                            <span>{w.feasible ? formatDurationSeconds(w.total_travel_sec) : w.reason_code}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </details>
            )}

            <div className="umap-dir-footer">
              <Link
                className="link-btn text-xs"
                to={buildPlannerHref({ mode, originName: originPoi?.name, destinationName: destPoi?.name, departureIso })}
              >
                {isVi ? 'Đưa chặng này sang Lập lịch trình →' : 'Send this leg to Trip Planner →'}
              </Link>
            </div>
          </div>
        )}
      </aside>
    </div>
  )
}
