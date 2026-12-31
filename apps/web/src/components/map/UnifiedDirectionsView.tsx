import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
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
  routingPoint,
  vietnamDeparture,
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
  const [capabilitiesError, setCapabilitiesError] = useState(false)
  const [capabilities, setCapabilities] = useState<RoutingCapabilities | null>(null)
  const [placesFailed, setPlacesFailed] = useState(false)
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

  const revision = useRef(0)
  const gpsRequest = useRef(0)
  useEffect(() => {
    // A different route invalidates the summary and any pending results for the previous leg.
    setDetailed(null)
    setOriginEntrance(null)
    setDestEntrance(null)
    setContextSnap(null)
    setCorridorResult(null)
    setInsertionResult(null)
    setWindowsResult(null)
    setLoading(false)
    setToolBusy(null)
    setError('')
    return () => { revision.current++ }
  }, [originId, destId, mode, departureLocal, requireWheelchair, gpsCoords, user?.id])

  function clearGps() {
    gpsRequest.current++
    setGpsCoords(null)
    setGpsNote('')
  }

  const selectableModes = useMemo(
    () => filterSelectableModes(capabilities?.supported_modes),
    [capabilities?.supported_modes],
  )

  useEffect(() => {
    let active = true
    void getPOIs('citywide')
      .then((rows) => {
        if (!active) return
        setPlacesFailed(rows.length < 2)
        setPois(rows)
        if (rows.length >= 2) {
          const validDest = initialDestId && rows.some((r) => r.id === initialDestId) ? initialDestId : ''
          const validOrigin = initialOriginId && rows.some((r) => r.id === initialOriginId) ? initialOriginId : ''
          const chosenDest = validDest || (rows[1].id !== validOrigin ? rows[1].id : rows[0].id)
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
        if (active) { setPlacesFailed(true); setPois([]) }
      })

    setCapabilities(null)
    setCapabilitiesError(false)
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
          if (active) setCapabilitiesError(true)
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

  const departureIso = departureLocal ? `${departureLocal}:00+07:00` : ''
  const origin = routingPoint(originPoi, originEntrance, gpsCoords)
  const destination = routingPoint(destPoi, destEntrance)
  const samePoint = Boolean(origin && origin.id === destination?.id)
  const validLeg = Boolean(origin && destination && !samePoint && vietnamDeparture(departureIso))
  const busy = loading || Boolean(toolBusy)
  const routeDisabled = !canRoute || !capabilities?.configured || busy || !validLeg || !selectableModes.includes(mode)
  const duration = (seconds: number | null | undefined) => formatDurationSeconds(seconds, locale)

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
    if (gpsCoords) return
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
    const request = ++gpsRequest.current
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        if (request !== gpsRequest.current) return
        setGpsCoords([pos.coords.latitude, pos.coords.longitude])
        setGpsNote(isVi ? 'Đã lấy vị trí tạm thời trên trình duyệt.' : 'Temporary browser location loaded.')
      },
      () => {
        if (request !== gpsRequest.current) return
        setGpsNote(isVi ? 'Không lấy được GPS. Hãy chọn điểm đi thủ công.' : 'GPS denied. Pick origin manually.')
      },
      { enableHighAccuracy: false, timeout: 8000 },
    )
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (routeDisabled || !destPoi) return
    const request = ++revision.current
    setContextSnap(null)
    setError('')
    setDetailed(null)
    setCorridorResult(null)
    setInsertionResult(null)
    setWindowsResult(null)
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
      if (request !== revision.current) return
      setOriginEntrance(oEnt)
      setDestEntrance(dEnt)

      const originEp = routingPoint(originPoi, oEnt, gpsCoords)
      const destEp = routingPoint(destPoi, dEnt)
      if (!originEp || !destEp) return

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
      if (request !== revision.current) return
      setDetailed(res)
      if (res?.context) setContextSnap(res.context)
      else if (originEp.latitude != null && originEp.longitude != null) {
        void getRoutingContext(originEp.latitude, originEp.longitude).then((snap) => {
          if (request === revision.current) setContextSnap(snap)
        }).catch(() => undefined)
      }
    } catch (reason) {
      if (request === revision.current) setError(apiErrorMessage(reason, locale))
    } finally {
      if (request === revision.current) setLoading(false)
    }
  }

  async function runCorridor() {
    if (routeDisabled || !origin || !destination) return
    const request = revision.current
    setToolBusy('corridor')
    setError('')
    try {
      const res = await searchRoutingCorridor({
        origin,
        destination,
        mode,
        departure_at: departureIso,
        buffer_m: 450,
        max_candidates: 8,
        network_version: mode === 'walking' ? capabilities?.walking_network_version ?? null : null,
      })
      if (request === revision.current) setCorridorResult(res)
    } catch (reason) {
      if (request === revision.current) setError(apiErrorMessage(reason, locale))
    } finally {
      if (request === revision.current) setToolBusy(null)
    }
  }

  async function runInsertion() {
    if (routeDisabled || !origin || !destination || !candidatePoi || candidateId === origin.id || candidateId === destination.id) return
    const request = revision.current
    setInsertionResult(null)
    setToolBusy('insertion')
    setError('')
    try {
      const res = await computeRoutingInsertionCost({
        from_point: origin,
        to_point: destination,
        candidate_poi: { id: candidatePoi.id, latitude: candidatePoi.latitude, longitude: candidatePoi.longitude },
        mode,
        departure_at: departureIso,
        visit_duration_sec: 1800,
        network_version: mode === 'walking' ? capabilities?.walking_network_version ?? null : null,
      })
      if (request === revision.current) setInsertionResult(res)
    } catch (reason) {
      if (request === revision.current) setError(apiErrorMessage(reason, locale))
    } finally {
      if (request === revision.current) setToolBusy(null)
    }
  }

  async function runDepartureGrid() {
    if (routeDisabled || !origin || !destination) return
    const request = revision.current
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
          { ...origin, visit_duration_sec: 900 },
          { ...destination, visit_duration_sec: 1800 },
        ],
      })
      if (request === revision.current) setWindowsResult(res)
    } catch (reason) {
      if (request === revision.current) setError(apiErrorMessage(reason, locale))
    } finally {
      if (request === revision.current) setToolBusy(null)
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

  const returnPath = `/map?${new URLSearchParams({ tab: 'directions', origin: gpsCoords ? '' : originId, dest: destId })}`

  return (
    <div className="umap-canvas-wrap">
      <MapContainer center={mapCenter} zoom={14} className="umap-leaflet" zoomControl={false}>
        <GoongTileLayer styleKey={basemapStyle} />
        <FitBounds positions={fitPoints} />
        {originPoi && origin && !gpsCoords && (
          <Marker position={[origin.latitude, origin.longitude]}>
            <Popup>{isVi ? `Điểm đi: ${originPoi.name}` : `Origin: ${originPoi.name}`}</Popup>
          </Marker>
        )}
        {gpsCoords && (
          <Marker position={gpsCoords}>
            <Popup>{isVi ? 'Vị trí GPS tạm thời' : 'Temporary GPS position'}</Popup>
          </Marker>
        )}
        {destPoi && destination && (
          <Marker position={[destination.latitude, destination.longitude]}>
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
                  <select id="umap-origin" value={gpsCoords ? '' : originId} disabled={Boolean(gpsCoords)} onChange={(e) => setOriginId(e.target.value)}>
                    {gpsCoords && <option value="">{isVi ? 'Vị trí hiện tại' : 'Current location'}</option>}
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
                  disabled={Boolean(gpsCoords)}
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
                      if (!e.target.checked) clearGps()
                    }}
                  />
                  <span>{isVi ? 'Dùng GPS hiện tại (không lưu)' : 'Use temporary GPS'}</span>
                </label>
                {gpsCoords ? (
                  <button type="button" className="link-btn text-xs" onClick={clearGps}>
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
                  <input id="umap-depart" type="datetime-local" required value={departureLocal} onChange={(e) => setDepartureLocal(e.target.value)} />
                </div>
                <label className="umap-check-inline">
                  <input type="checkbox" checked={requireWheelchair} onChange={(e) => setRequireWheelchair(e.target.checked)} />
                  <span>{isVi ? 'Ưu tiên lối đi xe lăn' : 'Wheelchair-accessible entrance'}</span>
                </label>
              </div>

              <button
                type="submit"
                className="btn-plate w-full justify-center"
                disabled={routeDisabled}
              >
                {loading ? (isVi ? 'Đang tính tuyến đường...' : 'Calculating route...') : isVi ? 'Tìm đường ngay' : 'Find route'}
              </button>

              {samePoint && <p role="alert">{isVi ? 'Hãy chọn điểm đến khác điểm đi.' : 'Choose a destination different from the origin.'}</p>}
              {placesFailed && <p role="alert">{isVi ? 'Không đủ địa điểm để chỉ đường. Hãy tải lại trang.' : 'Too few places to route. Reload the page.'}</p>}
              {canRoute && capabilities?.configured === false && <p role="status">{isVi ? 'Máy chủ chưa cấu hình dịch vụ chỉ đường.' : 'Routing has not been configured on the server.'}</p>}
              {canRoute && capabilitiesError && <p role="alert">{isVi ? 'Chưa tải được phương tiện. Hãy tải lại trang.' : 'Travel modes unavailable. Reload the page.'}</p>}
              {canRoute && capabilities?.configured && !selectableModes.length && <p role="status">{isVi ? 'Chưa có phương tiện khả dụng.' : 'No travel modes available.'}</p>}
              {error && <div role="alert" className="form-alert-3d">{error}</div>}
            </form>

            {/* Route Result Summary */}
            {routeData && (
              <section className="umap-route-summary" aria-live="polite">
                <div className="umap-route-kpi">
                  <strong>{duration(routeData.duration_sec)}</strong>
                  <span>{formatDistanceMeters(routeData.distance_m)}</span>
                </div>
                {routeData.status !== 'ok' && (
                  <p role="status">{routeData.status === 'fallback_haversine'
                    ? (isVi ? 'Ước tính theo đường chim bay.' : 'Straight-line estimate.')
                    : (isVi ? 'Chưa tìm được tuyến đường khả dụng.' : 'No usable route found.')}</p>
                )}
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
                          <small>{formatDistanceMeters(step.distance_m)} · {duration(step.duration_sec)}</small>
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
                    <select id="umap-cand" value={candidateId} disabled={busy} onChange={(e) => { setCandidateId(e.target.value); setInsertionResult(null); setError('') }}>
                      {pois.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </select>
                  </div>
                  <div className="umap-adv-btns">
                    <button type="button" className="btn-line btn-sm" disabled={routeDisabled || !candidatePoi || candidateId === origin?.id || candidateId === destination?.id} onClick={() => void runInsertion()}>
                      {toolBusy === 'insertion' ? '...' : isVi ? 'Tính độ trễ khi ghé' : 'Detour cost'}
                    </button>
                    <button type="button" className="btn-line btn-sm" disabled={routeDisabled} onClick={() => void runCorridor()}>
                      {toolBusy === 'corridor' ? '...' : isVi ? 'Gợi ý dọc tuyến' : 'Corridor stops'}
                    </button>
                    <button type="button" className="btn-line btn-sm" disabled={routeDisabled} onClick={() => void runDepartureGrid()}>
                      {toolBusy === 'windows' ? '...' : isVi ? 'So sánh giờ đi' : 'Departure grid'}
                    </button>
                  </div>

                  {insertionResult && insertionResult.status !== 'ok' && (
                    <p role="status">{isVi ? 'Chưa tính được chi phí ghé thêm.' : 'Detour estimate unavailable.'}</p>
                  )}
                  {insertionResult?.status === 'ok' && (
                    <div className="umap-tool-result">
                      <strong>{isVi ? 'Ghé thêm điểm:' : 'Detour impact:'}</strong>{' '}
                      +{duration(insertionResult.delta_travel_sec)} ({isVi ? 'tổng trễ' : 'total'}{' '}
                      {duration(insertionResult.total_impact_sec)})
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
                              <span>+{duration(c.detour_duration_sec)}</span>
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
                            <strong>{vietnamDeparture(w.departure_at)?.startTime ?? '—'}</strong>
                            <span>{w.feasible ? duration(w.total_travel_sec) : w.reason_code}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </details>
            )}

            {validLeg && <div className="umap-dir-footer">
              <Link
                className="link-btn text-xs"
                to={buildPlannerHref({ mode, originId: gpsCoords ? undefined : originPoi?.id, destinationId: destPoi?.id, departureIso })}
              >
                {isVi ? 'Đưa chặng này sang Lập lịch trình →' : 'Send this leg to Trip Planner →'}
              </Link>
              {gpsCoords && <small>{isVi ? 'GPS chỉ dùng tạm thời. Hãy chọn điểm đi trong Planner.' : 'GPS is temporary. Choose a start point in Planner.'}</small>}
            </div>}
          </div>
        )}
      </aside>
    </div>
  )
}
