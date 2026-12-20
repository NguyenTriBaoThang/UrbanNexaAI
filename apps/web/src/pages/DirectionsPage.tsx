import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from 'react-leaflet'
import L from 'leaflet'
import {
  AlertTriangle,
  ArrowLeftRight,
  ArrowRight,
  Bike,
  Car,
  Clock3,
  Compass,
  Footprints,
  LocateFixed,
  MapPin,
  Navigation,
  Route,
  Search,
  Sparkles,
} from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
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
} from '../api/client'
import { TiltCard3D } from '../components/3d/TiltCard3D'
import {
  buildPlannerHref,
  filterSelectableModes,
  formatDistanceMeters,
  formatDurationSeconds,
  leafletPositionsFromRoute,
  type SupportedUiMode,
} from '../components/trip/directions'
import { useTranslation } from '../i18n'
import type { POI, RoutingCapabilities } from '../types'

const SAIGON_CENTER: [number, number] = [10.7769, 106.7009]

function FitBounds({ positions }: { positions: [number, number][] }) {
  const map = useMap()
  useEffect(() => {
    if (positions.length >= 2) {
      map.fitBounds(L.latLngBounds(positions), { padding: [36, 36], maxZoom: 16 })
    } else if (positions.length === 1) {
      map.setView(positions[0], 15)
    }
  }, [map, positions])
  return null
}

const MODE_META: Record<SupportedUiMode, { vi: string; en: string; Icon: typeof Bike }> = {
  walking: { vi: 'Đi bộ', en: 'Walking', Icon: Footprints },
  motorcycle: { vi: 'Xe máy', en: 'Motorcycle', Icon: Bike },
  car: { vi: 'Ô tô', en: 'Car', Icon: Car },
}

function defaultDepartureLocal(): string {
  const now = new Date(Date.now() + 10 * 60_000)
  const tzOffsetMs = 7 * 60 * 60_000
  return new Date(now.getTime() + tzOffsetMs).toISOString().slice(0, 16)
}

export function DirectionsPage() {
  const { locale } = useTranslation()
  const isVi = locale === 'vi'
  const [searchParams] = useSearchParams()
  const requestedOrigin = searchParams.get('origin') || ''
  const requestedDest = searchParams.get('dest') || ''

  const [capabilities, setCapabilities] = useState<RoutingCapabilities | null>(null)
  const [pois, setPois] = useState<POI[]>([])
  const [originId, setOriginId] = useState(requestedOrigin)
  const [destId, setDestId] = useState(requestedDest)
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

  const selectableModes = useMemo(
    () => filterSelectableModes(capabilities?.supported_modes),
    [capabilities?.supported_modes],
  )

  useEffect(() => {
    let active = true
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
    void getPOIs('citywide')
      .then((rows) => {
        if (!active) return
        setPois(rows)
        if (rows.length >= 2) {
          const validOrigin = requestedOrigin && rows.some((r) => r.id === requestedOrigin) ? requestedOrigin : ''
          const validDest = requestedDest && rows.some((r) => r.id === requestedDest) ? requestedDest : ''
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
    return () => {
      active = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const originPoi = useMemo(() => pois.find((p) => p.id === originId) ?? null, [pois, originId])
  const destPoi = useMemo(() => pois.find((p) => p.id === destId) ?? null, [pois, destId])
  const candidatePoi = useMemo(() => pois.find((p) => p.id === candidateId) ?? null, [pois, candidateId])

  const departureIso = useMemo(() => {
    if (!departureLocal) return new Date().toISOString()
    return `${departureLocal}:00+07:00`
  }, [departureLocal])

  const routePositions = useMemo(
    () => leafletPositionsFromRoute(detailed?.route),
    [detailed?.route],
  )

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
      setGpsNote(
        isVi
          ? 'Cần tick đồng ý sử dụng GPS trước khi lấy tọa độ thiết bị.'
          : 'Check consent before reading device GPS location.',
      )
      return
    }
    if (!('geolocation' in navigator)) {
      setGpsNote(isVi ? 'Trình duyệt không hỗ trợ định vị GPS.' : 'Browser geolocation is unavailable.')
      return
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setGpsCoords([pos.coords.latitude, pos.coords.longitude])
        setGpsNote(isVi ? 'Đã lấy vị trí tạm thời trên trình duyệt (không ghi log).' : 'Temporary browser position loaded.')
      },
      () => {
        setGpsNote(isVi ? 'Bạn đã từ chối quyền GPS. Hãy chọn địa điểm thủ công.' : 'GPS denied. Pick an origin manually.')
      },
      { enableHighAccuracy: false, timeout: 8000 },
    )
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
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
      const originEntPromise = originPoi && !gpsCoords
        ? selectPoiEntrance({ poi_id: originPoi.id, mode, at_time: departureIso, require_wheelchair: requireWheelchair }).catch(() => null)
        : Promise.resolve(null)
      const destEntPromise = selectPoiEntrance({ poi_id: destPoi.id, mode, at_time: departureIso, require_wheelchair: requireWheelchair }).catch(() => null)
      const [oEnt, dEnt] = await Promise.all([originEntPromise, destEntPromise])
      setOriginEntrance(oEnt)
      setDestEntrance(dEnt)

      const originEp = gpsCoords
        ? { id: 'current-gps', latitude: gpsCoords[0], longitude: gpsCoords[1] }
        : oEnt?.entrance_id && oEnt?.latitude != null
          ? { id: originPoi!.id, entrance_id: oEnt.entrance_id, latitude: oEnt.latitude, longitude: oEnt.longitude }
          : { id: originPoi!.id, latitude: originPoi!.latitude, longitude: originPoi!.longitude }

      const destEp = dEnt?.entrance_id && dEnt?.latitude != null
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
    if (!originPoi || !destPoi) return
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
    if (!originPoi || !destPoi || !candidatePoi) return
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
    if (!originPoi || !destPoi) return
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

  return (
    <div className="page-wrap travel-route-studio">
      <header className="travel-route-banner">
        <div style={{ maxWidth: 740 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', marginBottom: 8 }}>
            <span className="saigon-eyebrow" style={{ marginBottom: 0 }}>
              <Navigation size={13} style={{ display: 'inline', marginRight: 6 }} aria-hidden="true" />
              {isVi ? 'Lộ trình & Chỉ đường Sài Gòn' : 'Saigon Directions & Route Studio'}
            </span>
            <span className="travel-pilot-pill">
              <Compass size={11} aria-hidden="true" />
              <span>{isVi ? 'Mạng giao thông thật' : 'Real Street Network'}</span>
            </span>
          </div>
          <h1 className="page-heading-3d">
            {isVi ? 'Tìm đường & Khám phá điểm ghé dọc hành trình' : 'Smart Directions & Along-the-Way Stops'}
          </h1>
          <p className="page-subtext-3d" style={{ marginTop: 8, color: 'var(--sg-ink-secondary)' }}>
            {isVi
              ? 'Toàn bộ quãng đường, thời gian di chuyển (ETA), lối vào cổng địa điểm và gợi ý ghé ngang đều được tính trực tiếp từ mạng lưới giao thông thực tế.'
              : 'All distances, ETAs, entrance selections, and corridor detour suggestions come straight from the verified street network.'}
          </p>
        </div>

        <Link to="/map-3d" className="saigon-section-link">
          <Compass size={15} aria-hidden="true" />
          <span>{isVi ? 'Xem Bản đồ 3D' : 'Open 3D Map'}</span>
        </Link>
      </header>

      <div className="travel-route-studio-grid">
        <form onSubmit={handleSubmit} className="travel-route-panel">
          <div className="travel-field-group">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
              <label htmlFor="dir-origin" className="travel-field-label">
                <MapPin size={14} style={{ color: 'var(--sg-primary)' }} aria-hidden="true" />
                {isVi ? 'Điểm xuất phát' : 'Origin'}
              </label>
              <button
                type="button"
                onClick={swapOriginAndDest}
                className="text-xs font-bold inline-flex items-center gap-1 hover:underline"
                style={{ color: 'var(--sg-primary)', background: 'transparent', border: 0, cursor: 'pointer' }}
                title={isVi ? 'Đổi chiều đi / đến' : 'Swap origin and destination'}
              >
                <ArrowLeftRight size={13} />
                <span>{isVi ? 'Đổi chiều' : 'Swap'}</span>
              </button>
            </div>
            <select
              id="dir-origin"
              className="travel-select"
              value={originId}
              disabled={Boolean(gpsCoords)}
              onChange={(e) => setOriginId(e.target.value)}
            >
              {pois.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.district || 'TP.HCM'})
                </option>
              ))}
            </select>
            {originEntrance && (
              <small style={{ color: originEntrance.used_poi_center_fallback ? 'var(--sg-accent)' : 'var(--sg-ink-muted)', fontSize: 12 }}>
                {originEntrance.used_poi_center_fallback
                  ? (isVi ? `Dùng tâm địa điểm (${originEntrance.warning})` : `POI center fallback (${originEntrance.warning})`)
                  : (isVi ? `Cổng đón: ${originEntrance.label || originEntrance.entrance_id}` : `Entrance: ${originEntrance.label || originEntrance.entrance_id}`)}
              </small>
            )}
          </div>

          <div className="travel-gps-box">
            <label style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 12.5, cursor: 'pointer', color: 'var(--sg-ink)' }}>
              <input
                type="checkbox"
                checked={gpsConsent}
                onChange={(e) => {
                  setGpsConsent(e.target.checked)
                  if (!e.target.checked) setGpsCoords(null)
                }}
              />
              <span>{isVi ? 'Đồng ý dùng vị trí GPS tạm thời (không lưu)' : 'Consent to temporary browser GPS (not stored)'}</span>
            </label>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button type="button" className="btn-secondary-3d" onClick={requestGpsPosition} style={{ fontSize: 12, padding: '6px 11px', minHeight: 34 }}>
                <LocateFixed size={13} /> {isVi ? 'Lấy vị trí hiện tại' : 'Use GPS'}
              </button>
              {gpsCoords && (
                <button type="button" className="btn-secondary-3d" onClick={() => setGpsCoords(null)} style={{ fontSize: 12, padding: '6px 11px', minHeight: 34 }}>
                  {isVi ? 'Hủy GPS' : 'Clear GPS'}
                </button>
              )}
            </div>
            {gpsNote && <small style={{ color: 'var(--sg-ink-muted)', fontSize: 12 }}>{gpsNote}</small>}
          </div>

          <div className="travel-field-group">
            <label htmlFor="dir-dest" className="travel-field-label">
              <Navigation size={14} style={{ color: 'var(--sg-accent)' }} aria-hidden="true" />
              {isVi ? 'Điểm đến' : 'Destination'}
            </label>
            <select
              id="dir-dest"
              className="travel-select"
              value={destId}
              onChange={(e) => setDestId(e.target.value)}
            >
              {pois.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.district || 'TP.HCM'})
                </option>
              ))}
            </select>
            {destEntrance && (
              <small style={{ color: destEntrance.used_poi_center_fallback ? 'var(--sg-accent)' : 'var(--sg-ink-muted)', fontSize: 12 }}>
                {destEntrance.used_poi_center_fallback
                  ? (isVi ? `Dùng tâm địa điểm (${destEntrance.warning})` : `POI center fallback (${destEntrance.warning})`)
                  : (isVi ? `Cổng vào: ${destEntrance.label || destEntrance.entrance_id}` : `Entrance: ${destEntrance.label || destEntrance.entrance_id}`)}
              </small>
            )}
          </div>

          <div className="travel-field-group">
            <span className="travel-field-label">{isVi ? 'Phương tiện di chuyển' : 'Travel mode'}</span>
            <div className="travel-mode-grid">
              {(['walking', 'motorcycle', 'car'] as SupportedUiMode[]).map((m) => {
                const enabled = selectableModes.includes(m)
                const { Icon } = MODE_META[m]
                const active = mode === m
                return (
                  <button
                    key={m}
                    type="button"
                    disabled={!enabled}
                    onClick={() => setMode(m)}
                    className={`travel-mode-btn ${active ? 'active' : ''}`}
                    title={enabled ? undefined : (isVi ? 'Provider hiện tại chưa hỗ trợ phương tiện này' : 'Not supported by active provider')}
                  >
                    <Icon size={17} />
                    <span>{isVi ? MODE_META[m].vi : MODE_META[m].en}</span>
                  </button>
                )
              })}
            </div>
            {capabilities && !selectableModes.includes('walking') && (
              <small style={{ color: 'var(--sg-ink-muted)', fontSize: 12 }}>
                {isVi
                  ? 'Đồ thị đi bộ Valhalla đang tắt — không tự động chuyển đi bộ sang xe máy/ô tô.'
                  : 'Valhalla walking graph offline — walking never falls back to driving.'}
              </small>
            )}
          </div>

          <div className="travel-field-group">
            <label htmlFor="dir-depart" className="travel-field-label">
              <Clock3 size={14} style={{ color: 'var(--sg-gold)' }} aria-hidden="true" />
              {isVi ? 'Giờ xuất phát (GMT+7)' : 'Departure (GMT+7)'}
            </label>
            <input
              id="dir-depart"
              className="travel-datetime-input"
              type="datetime-local"
              value={departureLocal}
              onChange={(e) => setDepartureLocal(e.target.value)}
            />
          </div>

          <label style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 12.5, cursor: 'pointer', color: 'var(--sg-ink-secondary)' }}>
            <input type="checkbox" checked={requireWheelchair} onChange={(e) => setRequireWheelchair(e.target.checked)} />
            <span>{isVi ? 'Ưu tiên lối vào thân thiện xe lăn' : 'Require wheelchair-accessible entrance'}</span>
          </label>

          <button type="submit" className="place-action-btn-route" style={{ minHeight: 46, fontSize: 14 }} disabled={loading || selectableModes.length === 0}>
            <Route size={16} />
            <span>{loading ? (isVi ? 'Đang tìm lộ trình…' : 'Routing…') : (isVi ? 'Khám phá lộ trình' : 'Get route')}</span>
          </button>

          {error && (
            <div role="alert" style={{ padding: 12, borderRadius: 12, border: '1px solid rgba(244,63,94,0.35)', background: 'rgba(244,63,94,0.09)', fontSize: 13 }}>
              {error}
            </div>
          )}

          <div style={{ borderTop: '1.5px dashed var(--sg-border-strong)', paddingTop: 14, display: 'grid', gap: 9 }}>
            <strong style={{ fontSize: 13, color: 'var(--sg-ink)' }}>
              {isVi ? 'Gợi ý điểm ghé ngang & Khung giờ đẹp' : 'Along-the-Way Stops & Departure Windows'}
            </strong>
            <label htmlFor="dir-cand" style={{ fontSize: 12, color: 'var(--sg-ink-muted)' }}>
              {isVi ? 'Thử chèn thêm một điểm dừng:' : 'Test adding a stop (Detour):'}
            </label>
            <select
              id="dir-cand"
              className="travel-select"
              style={{ minHeight: 38, fontSize: 12.5 }}
              value={candidateId}
              onChange={(e) => setCandidateId(e.target.value)}
            >
              {pois.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <button type="button" className="btn-secondary-3d" disabled={Boolean(toolBusy)} onClick={() => void runCorridor()} style={{ fontSize: 12, padding: '6px 11px', minHeight: 36 }}>
                <Search size={13} /> {toolBusy === 'corridor' ? '…' : (isVi ? 'Điểm ghé dọc tuyến' : 'Corridor stops')}
              </button>
              <button type="button" className="btn-secondary-3d" disabled={Boolean(toolBusy)} onClick={() => void runInsertion()} style={{ fontSize: 12, padding: '6px 11px', minHeight: 36 }}>
                <Sparkles size={13} /> {toolBusy === 'insertion' ? '…' : (isVi ? 'Độ lệch thời gian' : 'Detour cost')}
              </button>
              <button type="button" className="btn-secondary-3d" disabled={Boolean(toolBusy)} onClick={() => void runDepartureGrid()} style={{ fontSize: 12, padding: '6px 11px', minHeight: 36 }}>
                <Compass size={13} /> {toolBusy === 'windows' ? '…' : (isVi ? 'So sánh giờ đi' : 'Departures')}
              </button>
            </div>
          </div>

          <Link
            to={buildPlannerHref({
              mode,
              originName: originPoi?.name,
              destinationName: destPoi?.name,
              departureIso,
            })}
            className="place-action-btn-secondary"
          >
            <span>{isVi ? 'Đưa chặng này vào Bộ lập lịch trình' : 'Open in Trip Planner'}</span>
            <ArrowRight size={15} />
          </Link>
        </form>

        <div style={{ display: 'grid', gap: 18 }}>
          <div className="travel-map-card-3d">
            <MapContainer center={mapCenter} zoom={13} style={{ width: '100%', height: '100%' }}>
              <TileLayer
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                attribution="&copy; OpenStreetMap contributors"
              />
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
                <Polyline positions={routePositions} pathOptions={{ color: '#08705C', weight: 5, opacity: 0.92 }} />
              )}
            </MapContainer>
          </div>

          {routeData && (
            <TiltCard3D maxTilt={4} scale={1.006} elevation="postcard">
              <section className="travel-boarding-ticket-3d">
                <div className="travel-ticket-metrics">
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
                    <strong className="travel-eta-big">{formatDurationSeconds(routeData.duration_sec)}</strong>
                    <span className="travel-distance-pill">{formatDistanceMeters(routeData.distance_m)}</span>
                  </div>
                  <span className="travel-pilot-pill">
                    {routeData.status} · cache: {detailed.cache_status}
                  </span>
                </div>

                <div style={{ fontSize: 12.5, color: 'var(--sg-ink-muted)', display: 'flex', flexWrap: 'wrap', gap: 14 }}>
                  <span>Provider: <strong style={{ color: 'var(--sg-ink)' }}>{routeData.source}</strong></span>
                  <span>Network: <code>{routeData.network_version || 'unknown'}</code></span>
                  <span>Realtime traffic: {routeData.is_realtime ? 'yes' : 'no'}</span>
                  {routeData.reason_code && <span>Reason: <code>{routeData.reason_code}</code></span>}
                </div>

                {(detailed.stale || warnings.length > 0) && (
                  <div role="status" style={{ display: 'flex', gap: 8, alignItems: 'flex-start', padding: 11, borderRadius: 12, background: 'rgba(245,158,11,0.12)', border: '1px solid rgba(245,158,11,0.35)', fontSize: 12.5 }}>
                    <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
                    <div>
                      {detailed.stale && <div>{isVi ? 'Cảnh báo: phiên bản đồ thị cũ (stale), nên tính lại tuyến.' : 'Warning: stale network version.'}</div>}
                      {warnings.map((w) => <div key={w}>{w}</div>)}
                    </div>
                  </div>
                )}

                {detailed.eta_interval && (
                  <div style={{ fontSize: 12.5, color: 'var(--sg-ink-secondary)' }}>
                    <strong>ETA:</strong>{' '}
                    {detailed.eta_interval.calibrated
                      ? `P10 ${formatDurationSeconds(detailed.eta_interval.p10_sec)} · P50 ${formatDurationSeconds(detailed.eta_interval.p50_sec)} · P90 ${formatDurationSeconds(detailed.eta_interval.p90_sec)}`
                      : detailed.eta_interval.note}
                  </div>
                )}

                {Array.isArray(detailed.maneuvers) && detailed.maneuvers.length > 0 && (
                  <details>
                    <summary style={{ cursor: 'pointer', fontSize: 13.5, fontWeight: 700, color: 'var(--sg-primary)' }}>
                      {isVi ? `Chỉ dẫn rẽ từng chặng (${detailed.maneuvers.length} bước)` : `Turn-by-turn steps (${detailed.maneuvers.length})`}
                    </summary>
                    <ol style={{ margin: '10px 0 0', paddingLeft: 20, fontSize: 13, display: 'grid', gap: 6, color: 'var(--sg-ink-secondary)' }}>
                      {detailed.maneuvers.map((step: any, idx: number) => (
                        <li key={idx}>
                          {step.instruction} <span style={{ color: 'var(--sg-ink-muted)' }}>({formatDistanceMeters(step.distance_m)}, {formatDurationSeconds(step.duration_sec)})</span>
                        </li>
                      ))}
                    </ol>
                  </details>
                )}
              </section>
            </TiltCard3D>
          )}

          {contextSnap && (
            <section className="travel-info-card">
              <strong style={{ color: 'var(--sg-ink)' }}>{isVi ? 'Thời tiết & Ngữ cảnh đường phố:' : 'Street Context Snapshot:'}</strong>{' '}
              Weather: <code>{contextSnap.status}</code>
              {contextSnap.weather?.temperature_c != null ? ` (${contextSnap.weather.temperature_c}°C)` : ''} ·
              Traffic: <code>{contextSnap.traffic?.status ?? 'unknown'}</code> (realtime: no) ·
              Flood: <code>{contextSnap.flood?.risk_state ?? 'unknown'}</code>
            </section>
          )}

          {corridorResult && (
            <section className="travel-info-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                <strong style={{ color: 'var(--sg-ink)' }}>
                  {isVi ? 'Điểm ghé thú vị dọc hành trình (xếp theo độ lệch thực):' : 'Along-the-way stops (ranked by real detour):'}
                </strong>
                <span style={{ fontSize: 12, color: 'var(--sg-ink-muted)' }}>
                  Index: <code>{corridorResult.spatial_index_mode}</code> · Excluded: {corridorResult.excluded?.length ?? 0}
                </span>
              </div>
              <div className="travel-corridor-chips">
                {(corridorResult.candidates ?? []).map((c: any) => (
                  <Link key={c.poi_id} to={`/places/${encodeURIComponent(c.poi_id)}`} className="travel-corridor-item">
                    <strong style={{ fontSize: 13.5 }}>{c.name}</strong>
                    <span style={{ fontSize: 12, color: 'var(--sg-primary)', fontWeight: 700 }}>
                      +{formatDurationSeconds(c.detour_duration_sec)} · {formatDistanceMeters(c.detour_distance_m)}
                    </span>
                  </Link>
                ))}
              </div>
            </section>
          )}

          {insertionResult && (
            <section className="travel-info-card">
              <strong style={{ color: 'var(--sg-ink)' }}>{isVi ? 'Độ lệch khi ghé thêm điểm:' : 'Detour insertion impact:'}</strong>{' '}
              Δtravel = <code>{formatDurationSeconds(insertionResult.delta_travel_sec)}</code> ·
              wait = <code>{formatDurationSeconds(insertionResult.wait_sec)}</code> ·
              total impact = <code>{formatDurationSeconds(insertionResult.total_impact_sec)}</code> ·
              feasible = <code>{String(insertionResult.downstream_feasible ?? insertionResult.status)}</code>
            </section>
          )}

          {windowsResult && (
            <section className="travel-info-card">
              <strong style={{ color: 'var(--sg-ink)' }}>{isVi ? 'So sánh khung giờ khởi hành (tham khảo):' : 'Departure window probe (not a guarantee):'}</strong>
              <ul style={{ margin: '8px 0 0', paddingLeft: 18, display: 'grid', gap: 4 }}>
                {(windowsResult.candidates ?? []).map((w: any) => (
                  <li key={w.departure_at}>
                    <strong>{String(w.departure_at).slice(11, 16)}</strong> — {w.feasible ? formatDurationSeconds(w.total_travel_sec) : w.reason_code}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
