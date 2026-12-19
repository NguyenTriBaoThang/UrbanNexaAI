import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from 'react-leaflet'
import L from 'leaflet'
import {
  AlertTriangle,
  ArrowRight,
  Bike,
  Car,
  Clock3,
  Compass,
  Footprints,
  LocateFixed,
  Navigation,
  Route,
  Search,
  Sparkles,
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
} from '../api/client'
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

  const [capabilities, setCapabilities] = useState<RoutingCapabilities | null>(null)
  const [pois, setPois] = useState<POI[]>([])
  const [originId, setOriginId] = useState('')
  const [destId, setDestId] = useState('')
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
          setOriginId((prev) => prev || rows[0].id)
          setDestId((prev) => prev || rows[1].id)
          if (rows.length >= 3) setCandidateId((prev) => prev || rows[2].id)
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
    <div className="page-wrap" style={{ paddingTop: 24, paddingBottom: 64 }}>
      <header style={{ marginBottom: 24 }}>
        <span className="section-eyebrow">
          <Navigation size={13} style={{ display: 'inline', marginRight: 6 }} aria-hidden="true" />
          {isVi ? 'M2 · Chỉ đường & ETA' : 'M2 · Routing & ETA'}
        </span>
        <h1 className="page-heading-3d" style={{ marginTop: 8 }}>
          {isVi ? 'Tìm đường theo mạng giao thông thật' : 'Network-Aware Directions & ETA'}
        </h1>
        <p className="page-subtext-3d" style={{ maxWidth: 740, marginTop: 8, color: 'var(--text-muted)' }}>
          {isVi
            ? 'Toàn bộ quãng đường, thời gian di chuyển (ETA), hình tuyến và cảnh báo đều lấy trực tiếp từ dịch vụ backend. Ứng dụng không tự vẽ đường thẳng hay tự tính ETA khi không có tuyến.'
            : 'All distances, ETAs, polylines, and warnings come straight from the backend routing service without client-side estimates or straight-line fallbacks.'}
        </p>
      </header>

      <div style={{ display: 'grid', gap: 20, gridTemplateColumns: 'minmax(300px, 390px) minmax(0, 1fr)', alignItems: 'start' }}>
        <form
          onSubmit={handleSubmit}
          style={{
            padding: 20,
            borderRadius: 16,
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            display: 'grid',
            gap: 14,
          }}
        >
          <div style={{ display: 'grid', gap: 6 }}>
            <label htmlFor="dir-origin" style={{ fontSize: 13, fontWeight: 600 }}>
              {isVi ? 'Điểm xuất phát' : 'Origin'}
            </label>
            <select
              id="dir-origin"
              value={originId}
              disabled={Boolean(gpsCoords)}
              onChange={(e) => setOriginId(e.target.value)}
              style={{ padding: '9px 12px', borderRadius: 10, border: '1px solid var(--border-subtle)', background: 'var(--bg-deep)', color: 'var(--text-main)' }}
            >
              {pois.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.district || 'TP.HCM'})
                </option>
              ))}
            </select>
            {originEntrance && (
              <small style={{ color: originEntrance.used_poi_center_fallback ? 'var(--tx-amber)' : 'var(--text-muted)' }}>
                {originEntrance.used_poi_center_fallback
                  ? (isVi ? `Dùng tâm POI (${originEntrance.warning})` : `POI center fallback (${originEntrance.warning})`)
                  : (isVi ? `Cổng: ${originEntrance.label || originEntrance.entrance_id}` : `Entrance: ${originEntrance.label || originEntrance.entrance_id}`)}
              </small>
            )}
          </div>

          <div style={{ display: 'grid', gap: 6, padding: 10, borderRadius: 10, background: 'rgba(16,185,129,0.06)', border: '1px solid var(--border-subtle)' }}>
            <label style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 12.5, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={gpsConsent}
                onChange={(e) => {
                  setGpsConsent(e.target.checked)
                  if (!e.target.checked) setGpsCoords(null)
                }}
              />
              <span>{isVi ? 'Tôi đồng ý dùng vị trí GPS tạm thời (không lưu)' : 'I consent to temporary browser GPS (not stored)'}</span>
            </label>
            <div style={{ display: 'flex', gap: 8 }}>
              <button type="button" className="btn-secondary-3d" onClick={requestGpsPosition} style={{ fontSize: 12, padding: '6px 10px' }}>
                <LocateFixed size={13} /> {isVi ? 'Lấy vị trí hiện tại' : 'Use GPS'}
              </button>
              {gpsCoords && (
                <button type="button" className="btn-secondary-3d" onClick={() => setGpsCoords(null)} style={{ fontSize: 12, padding: '6px 10px' }}>
                  {isVi ? 'Hủy GPS' : 'Clear GPS'}
                </button>
              )}
            </div>
            {gpsNote && <small style={{ color: 'var(--text-muted)' }}>{gpsNote}</small>}
          </div>

          <div style={{ display: 'grid', gap: 6 }}>
            <label htmlFor="dir-dest" style={{ fontSize: 13, fontWeight: 600 }}>
              {isVi ? 'Điểm đến' : 'Destination'}
            </label>
            <select
              id="dir-dest"
              value={destId}
              onChange={(e) => setDestId(e.target.value)}
              style={{ padding: '9px 12px', borderRadius: 10, border: '1px solid var(--border-subtle)', background: 'var(--bg-deep)', color: 'var(--text-main)' }}
            >
              {pois.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.district || 'TP.HCM'})
                </option>
              ))}
            </select>
            {destEntrance && (
              <small style={{ color: destEntrance.used_poi_center_fallback ? 'var(--tx-amber)' : 'var(--text-muted)' }}>
                {destEntrance.used_poi_center_fallback
                  ? (isVi ? `Dùng tâm POI (${destEntrance.warning})` : `POI center fallback (${destEntrance.warning})`)
                  : (isVi ? `Cổng: ${destEntrance.label || destEntrance.entrance_id}` : `Entrance: ${destEntrance.label || destEntrance.entrance_id}`)}
              </small>
            )}
          </div>

          <div style={{ display: 'grid', gap: 6 }}>
            <span style={{ fontSize: 13, fontWeight: 600 }}>{isVi ? 'Phương tiện' : 'Travel mode'}</span>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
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
                    className={active ? 'btn-primary-3d' : 'btn-secondary-3d'}
                    style={{ opacity: enabled ? 1 : 0.45, fontSize: 12.5, padding: '7px 12px' }}
                    title={enabled ? undefined : (isVi ? 'Provider hiện tại chưa hỗ trợ phương tiện này' : 'Not supported by active provider')}
                  >
                    <Icon size={14} /> {isVi ? MODE_META[m].vi : MODE_META[m].en}
                  </button>
                )
              })}
            </div>
            {capabilities && !selectableModes.includes('walking') && (
              <small style={{ color: 'var(--text-muted)' }}>
                {isVi
                  ? 'Chưa bật đồ thị đi bộ Valhalla — không tự động chuyển đi bộ sang xe máy/ô tô.'
                  : 'Valhalla walking graph offline — walking never falls back to driving.'}
              </small>
            )}
          </div>

          <div style={{ display: 'grid', gap: 6 }}>
            <label htmlFor="dir-depart" style={{ fontSize: 13, fontWeight: 600 }}>
              <Clock3 size={13} style={{ display: 'inline', marginRight: 5 }} aria-hidden="true" />
              {isVi ? 'Giờ xuất phát (GMT+7)' : 'Departure (GMT+7)'}
            </label>
            <input
              id="dir-depart"
              type="datetime-local"
              value={departureLocal}
              onChange={(e) => setDepartureLocal(e.target.value)}
              style={{ padding: '9px 12px', borderRadius: 10, border: '1px solid var(--border-subtle)', background: 'var(--bg-deep)', color: 'var(--text-main)' }}
            />
          </div>

          <label style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 12.5, cursor: 'pointer' }}>
            <input type="checkbox" checked={requireWheelchair} onChange={(e) => setRequireWheelchair(e.target.checked)} />
            <span>{isVi ? 'Ưu tiên lối vào xe lăn' : 'Require wheelchair-accessible entrance'}</span>
          </label>

          <button type="submit" className="btn-primary-3d" disabled={loading || selectableModes.length === 0}>
            <Route size={15} />
            <span>{loading ? (isVi ? 'Đang tìm tuyến…' : 'Routing…') : (isVi ? 'Tìm đường' : 'Get route')}</span>
          </button>

          {error && (
            <div role="alert" style={{ padding: 10, borderRadius: 10, border: '1px solid rgba(244,63,94,0.35)', background: 'rgba(244,63,94,0.08)', fontSize: 13 }}>
              {error}
            </div>
          )}

          <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: 12, display: 'grid', gap: 8 }}>
            <strong style={{ fontSize: 13 }}>{isVi ? 'Công cụ nâng cao (M2-11 / M2-12 / M2-14)' : 'Corridor & Time Tools'}</strong>
            <label htmlFor="dir-cand" style={{ fontSize: 12, color: 'var(--text-muted)' }}>
              {isVi ? 'Điểm chèn thử (Detour):' : 'Candidate stop (Detour):'}
            </label>
            <select
              id="dir-cand"
              value={candidateId}
              onChange={(e) => setCandidateId(e.target.value)}
              style={{ padding: '7px 10px', borderRadius: 8, border: '1px solid var(--border-subtle)', background: 'var(--bg-deep)', color: 'var(--text-main)', fontSize: 12.5 }}
            >
              {pois.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <button type="button" className="btn-secondary-3d" disabled={Boolean(toolBusy)} onClick={() => void runCorridor()} style={{ fontSize: 12, padding: '6px 10px' }}>
                <Search size={13} /> {toolBusy === 'corridor' ? '…' : (isVi ? 'Tìm dọc tuyến' : 'Corridor')}
              </button>
              <button type="button" className="btn-secondary-3d" disabled={Boolean(toolBusy)} onClick={() => void runInsertion()} style={{ fontSize: 12, padding: '6px 10px' }}>
                <Sparkles size={13} /> {toolBusy === 'insertion' ? '…' : (isVi ? 'Tính detour' : 'Detour cost')}
              </button>
              <button type="button" className="btn-secondary-3d" disabled={Boolean(toolBusy)} onClick={() => void runDepartureGrid()} style={{ fontSize: 12, padding: '6px 10px' }}>
                <Compass size={13} /> {toolBusy === 'windows' ? '…' : (isVi ? 'Thử giờ đi' : 'Departures')}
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
            className="btn-secondary-3d"
            style={{ justifyContent: 'center' }}
          >
            <span>{isVi ? 'Đưa sang Bộ lập lịch trình' : 'Open in Planner'}</span>
            <ArrowRight size={15} />
          </Link>
        </form>

        <div style={{ display: 'grid', gap: 16 }}>
          <div style={{ height: 460, borderRadius: 16, overflow: 'hidden', border: '1px solid var(--border-subtle)', background: 'var(--bg-surface)' }}>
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
                <Polyline positions={routePositions} pathOptions={{ color: '#08705C', weight: 5, opacity: 0.9 }} />
              )}
            </MapContainer>
          </div>

          {routeData && (
            <section style={{ padding: 20, borderRadius: 16, background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', display: 'grid', gap: 12 }}>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 16, alignItems: 'baseline' }}>
                  <strong style={{ fontSize: 22 }}>{formatDurationSeconds(routeData.duration_sec)}</strong>
                  <span style={{ fontSize: 16, color: 'var(--text-secondary)' }}>{formatDistanceMeters(routeData.distance_m)}</span>
                </div>
                <span className="pilot-ward-pill">
                  status: {routeData.status} · cache: {detailed.cache_status}
                </span>
              </div>

              <div style={{ fontSize: 12.5, color: 'var(--text-muted)', display: 'flex', flexWrap: 'wrap', gap: 12 }}>
                <span>Provider: <strong>{routeData.source}</strong></span>
                <span>Network version: <code>{routeData.network_version || 'unknown'}</code></span>
                <span>Realtime traffic: {routeData.is_realtime ? 'yes' : 'no'}</span>
                {routeData.reason_code && <span>Reason: <code>{routeData.reason_code}</code></span>}
              </div>

              {(detailed.stale || warnings.length > 0) && (
                <div role="status" style={{ display: 'flex', gap: 8, alignItems: 'flex-start', padding: 10, borderRadius: 10, background: 'rgba(245,158,11,0.12)', border: '1px solid rgba(245,158,11,0.35)', fontSize: 12.5 }}>
                  <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
                  <div>
                    {detailed.stale && <div>{isVi ? 'Cảnh báo: phiên bản đồ thị cũ (stale), nên tính lại tuyến.' : 'Warning: stale network version.'}</div>}
                    {warnings.map((w) => <div key={w}>{w}</div>)}
                  </div>
                </div>
              )}

              {detailed.eta_interval && (
                <div style={{ fontSize: 12.5, color: 'var(--text-muted)' }}>
                  ETA: {detailed.eta_interval.calibrated
                    ? `P10 ${formatDurationSeconds(detailed.eta_interval.p10_sec)} · P50 ${formatDurationSeconds(detailed.eta_interval.p50_sec)} · P90 ${formatDurationSeconds(detailed.eta_interval.p90_sec)}`
                    : detailed.eta_interval.note}
                </div>
              )}

              {Array.isArray(detailed.maneuvers) && detailed.maneuvers.length > 0 && (
                <details>
                  <summary style={{ cursor: 'pointer', fontSize: 13, fontWeight: 600 }}>
                    {isVi ? `Hướng dẫn rẽ chi tiết (${detailed.maneuvers.length} bước)` : `Turn-by-turn steps (${detailed.maneuvers.length})`}
                  </summary>
                  <ol style={{ margin: '10px 0 0', paddingLeft: 20, fontSize: 12.5, display: 'grid', gap: 6 }}>
                    {detailed.maneuvers.map((step: any, idx: number) => (
                      <li key={idx}>
                        {step.instruction} ({formatDistanceMeters(step.distance_m)}, {formatDurationSeconds(step.duration_sec)})
                      </li>
                    ))}
                  </ol>
                </details>
              )}
            </section>
          )}

          {contextSnap && (
            <section style={{ padding: 14, borderRadius: 14, background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', fontSize: 12.5, color: 'var(--text-secondary)' }}>
              <strong>{isVi ? 'Ngữ cảnh tuyến:' : 'Context snapshot:'}</strong>{' '}
              Weather: <code>{contextSnap.status}</code>
              {contextSnap.weather?.temperature_c != null ? ` (${contextSnap.weather.temperature_c}°C)` : ''} ·
              Traffic: <code>{contextSnap.traffic?.status ?? 'unknown'}</code> (realtime: no) ·
              Flood: <code>{contextSnap.flood?.risk_state ?? 'unknown'}</code>
            </section>
          )}

          {corridorResult && (
            <section style={{ padding: 16, borderRadius: 14, background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', fontSize: 12.5 }}>
              <strong>{isVi ? 'POI dọc tuyến (xếp theo detour thực):' : 'Corridor POIs (ranked by detour):'}</strong>
              <div>Index: <code>{corridorResult.spatial_index_mode}</code> · Excluded: {corridorResult.excluded?.length ?? 0}</div>
              <ul style={{ margin: '8px 0 0', paddingLeft: 18 }}>
                {(corridorResult.candidates ?? []).map((c: any) => (
                  <li key={c.poi_id}>{c.name} — +{formatDurationSeconds(c.detour_duration_sec)} ({formatDistanceMeters(c.detour_distance_m)})</li>
                ))}
              </ul>
            </section>
          )}

          {insertionResult && (
            <section style={{ padding: 16, borderRadius: 14, background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', fontSize: 12.5 }}>
              <strong>{isVi ? 'Chi phí chèn điểm:' : 'Insertion detour cost:'}</strong>{' '}
              Δtravel = <code>{formatDurationSeconds(insertionResult.delta_travel_sec)}</code> ·
              wait = <code>{formatDurationSeconds(insertionResult.wait_sec)}</code> ·
              total impact = <code>{formatDurationSeconds(insertionResult.total_impact_sec)}</code> ·
              feasible = <code>{String(insertionResult.downstream_feasible ?? insertionResult.status)}</code>
            </section>
          )}

          {windowsResult && (
            <section style={{ padding: 16, borderRadius: 14, background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', fontSize: 12.5 }}>
              <strong>{isVi ? 'Thử nghiệm khung giờ xuất phát (không bảo đảm):' : 'Departure window probe (not a guarantee):'}</strong>
              <ul style={{ margin: '8px 0 0', paddingLeft: 18 }}>
                {(windowsResult.candidates ?? []).map((w: any) => (
                  <li key={w.departure_at}>
                    {String(w.departure_at).slice(11, 16)} — {w.feasible ? formatDurationSeconds(w.total_travel_sec) : w.reason_code}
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
