import { useTheme } from '../theme'
import { areaLabel } from '../categories'
import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { MapContainer, Marker, Polyline, Popup, useMap } from 'react-leaflet'
import { GoongTileLayer } from '../components/map/GoongTileLayer'
import L from 'leaflet'
import { Bike, Car, Footprints, ArrowUpDown } from 'lucide-react'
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
  const theme = useTheme()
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

  const entranceNote = (e: typeof originEntrance) => e && (
    <small>
      {e.used_poi_center_fallback
        ? (isVi ? `Dùng tâm địa điểm (${e.warning})` : `Using the place centre (${e.warning})`)
        : `${isVi ? 'Lối vào' : 'Entrance'}: ${e.label || e.entrance_id}`}
    </small>
  )

  return (
    <div className="page-wrap dir-page">
      <form onSubmit={handleSubmit} className="dir-form">
        <h1>{isVi ? 'Tìm đường' : 'Directions'}</h1>
        <div className="dir-ends">
          <div className="field-group-3d">
            <label htmlFor="dir-origin">{isVi ? 'Từ' : 'From'}</label>
            <select id="dir-origin" value={originId} disabled={Boolean(gpsCoords)} onChange={(e) => setOriginId(e.target.value)}>
              {pois.map((p) => <option key={p.id} value={p.id}>{p.name} ({areaLabel(p.district) || 'TP. Hồ Chí Minh'})</option>)}
            </select>
            {entranceNote(originEntrance)}
          </div>
          <button type="button" className="dir-swap" onClick={swapOriginAndDest} aria-label={isVi ? 'Đổi chiều đi và đến' : 'Swap origin and destination'}>
            <ArrowUpDown size={18} aria-hidden="true" />
          </button>
          <div className="field-group-3d">
            <label htmlFor="dir-dest">{isVi ? 'Đến' : 'To'}</label>
            <select id="dir-dest" value={destId} onChange={(e) => setDestId(e.target.value)}>
              {pois.map((p) => <option key={p.id} value={p.id}>{p.name} ({areaLabel(p.district) || 'TP. Hồ Chí Minh'})</option>)}
            </select>
            {entranceNote(destEntrance)}
          </div>
        </div>

        <div className="dir-gps">
          <label className="check-row">
            <input
              type="checkbox"
              checked={gpsConsent}
              onChange={(e) => {
                setGpsConsent(e.target.checked)
                if (!e.target.checked) setGpsCoords(null)
              }}
            />
            <span>{isVi ? 'Cho phép dùng vị trí hiện tại, không lưu lại' : 'Allow my current location, not stored'}</span>
          </label>
          {gpsCoords
            ? <button type="button" className="link-btn" onClick={() => setGpsCoords(null)}>{isVi ? 'Bỏ vị trí hiện tại' : 'Clear location'}</button>
            : <button type="button" className="link-btn" onClick={requestGpsPosition}>{isVi ? 'Xuất phát từ chỗ tôi đứng' : 'Start from where I am'}</button>}
          {gpsNote && <small role="status">{gpsNote}</small>}
        </div>

        <fieldset className="dir-modes">
          <legend>{isVi ? 'Di chuyển bằng' : 'Travel by'}</legend>
          {(['walking', 'motorcycle', 'car'] as SupportedUiMode[]).map((m) => {
            const enabled = selectableModes.includes(m)
            const { Icon } = MODE_META[m]
            return (
              <button
                key={m}
                type="button"
                className="chip"
                disabled={!enabled}
                aria-pressed={mode === m}
                onClick={() => setMode(m)}
                title={enabled ? undefined : (isVi ? 'Dịch vụ chỉ đường hiện chưa hỗ trợ' : 'Not supported by the routing service')}
              >
                <Icon size={17} aria-hidden="true" />
                {isVi ? MODE_META[m].vi : MODE_META[m].en}
              </button>
            )
          })}
          {capabilities && !selectableModes.includes('walking') && (
            <small>{isVi ? 'Chỉ đường đi bộ đang tạm tắt. Hệ thống không tự đổi sang xe.' : 'Walking directions are offline. They never switch to driving.'}</small>
          )}
        </fieldset>

        <div className="field-group-3d">
          <label htmlFor="dir-depart">{isVi ? 'Giờ xuất phát (GMT+7)' : 'Departure (GMT+7)'}</label>
          <input id="dir-depart" type="datetime-local" value={departureLocal} onChange={(e) => setDepartureLocal(e.target.value)} />
        </div>

        <label className="check-row">
          <input type="checkbox" checked={requireWheelchair} onChange={(e) => setRequireWheelchair(e.target.checked)} />
          <span>{isVi ? 'Cần lối vào cho xe lăn' : 'Wheelchair-accessible entrance needed'}</span>
        </label>

        <button type="submit" className="btn-planner-submit" disabled={loading || selectableModes.length === 0}>
          {loading ? (isVi ? 'Đang tìm đường…' : 'Finding the way…') : (isVi ? 'Tìm đường' : 'Get directions')}
        </button>
        {error && <div role="alert" className="form-alert-3d">{error}</div>}

        <details className="dir-more">
          <summary>{isVi ? 'Ghé thêm dọc đường, so sánh giờ đi' : 'Add a stop, compare departure times'}</summary>
          <div className="field-group-3d">
            <label htmlFor="dir-cand">{isVi ? 'Điểm muốn ghé thêm' : 'Extra stop'}</label>
            <select id="dir-cand" value={candidateId} onChange={(e) => setCandidateId(e.target.value)}>
              {pois.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div className="dir-tools">
            <button type="button" className="btn-line btn-sm" disabled={Boolean(toolBusy)} onClick={() => void runInsertion()}>
              {toolBusy === 'insertion' ? (isVi ? 'Đang tính…' : 'Working…') : (isVi ? 'Ghé thì trễ bao lâu' : 'Cost of this stop')}
            </button>
            <button type="button" className="btn-line btn-sm" disabled={Boolean(toolBusy)} onClick={() => void runCorridor()}>
              {toolBusy === 'corridor' ? (isVi ? 'Đang tìm…' : 'Searching…') : (isVi ? 'Gợi ý điểm ghé' : 'Suggest stops')}
            </button>
            <button type="button" className="btn-line btn-sm" disabled={Boolean(toolBusy)} onClick={() => void runDepartureGrid()}>
              {toolBusy === 'windows' ? (isVi ? 'Đang so sánh…' : 'Comparing…') : (isVi ? 'So sánh giờ đi' : 'Compare times')}
            </button>
          </div>
        </details>

        <p className="dir-links">
          <Link to={buildPlannerHref({ mode, originName: originPoi?.name, destinationName: destPoi?.name, departureIso })}>
            {isVi ? 'Đưa chặng này vào lịch trình' : 'Add this leg to a trip plan'}
          </Link>
          <Link to="/map-3d">{isVi ? 'Xem bản đồ 3D' : 'Open the 3D map'}</Link>
        </p>
      </form>

      <div className="dir-result">
        <div className="dir-map">
          <MapContainer center={mapCenter} zoom={13} style={{ width: '100%', height: '100%' }}>
            <GoongTileLayer styleKey={theme === 'dark' ? 'dark' : 'streets'} />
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
              <Polyline positions={routePositions} pathOptions={{ color: '#2a639c', weight: 5, opacity: 0.92 }} />
            )}
          </MapContainer>
        </div>

        {routeData && (
          <section className="dir-answer" aria-live="polite">
            <p className="dir-time"><strong>{formatDurationSeconds(routeData.duration_sec)}</strong> {formatDistanceMeters(routeData.distance_m)}</p>
            {(detailed.stale || warnings.length > 0) && (
              <div role="status" className="form-alert-3d">
                {detailed.stale && <div>{isVi ? 'Bản đồ đường đã cũ, nên tính lại tuyến.' : 'The street network is out of date. Recalculate the route.'}</div>}
                {warnings.map((w) => <div key={w}>{w}</div>)}
              </div>
            )}
            {detailed.eta_interval && (
              <p>
                {detailed.eta_interval.calibrated
                  ? `${isVi ? 'Thường mất' : 'Usually'} ${formatDurationSeconds(detailed.eta_interval.p50_sec)}, ${isVi ? 'nhanh nhất' : 'fastest'} ${formatDurationSeconds(detailed.eta_interval.p10_sec)}, ${isVi ? 'chậm nhất' : 'slowest'} ${formatDurationSeconds(detailed.eta_interval.p90_sec)}`
                  : detailed.eta_interval.note}
              </p>
            )}
            {Array.isArray(detailed.maneuvers) && detailed.maneuvers.length > 0 && (
              <details>
                <summary>{isVi ? `Từng ngã rẽ (${detailed.maneuvers.length})` : `Turn by turn (${detailed.maneuvers.length})`}</summary>
                <ol>
                  {detailed.maneuvers.map((step: any, idx: number) => (
                    <li key={idx}>{step.instruction} <span>{formatDistanceMeters(step.distance_m)}, {formatDurationSeconds(step.duration_sec)}</span></li>
                  ))}
                </ol>
              </details>
            )}
            <p className="dir-source">
              {isVi ? 'Nguồn' : 'Source'}: {routeData.source}, {isVi ? 'bản đồ đường' : 'network'} {routeData.network_version || (isVi ? 'không rõ' : 'unknown')}.{' '}
              {routeData.is_realtime ? (isVi ? 'Có giao thông thời gian thực.' : 'Includes live traffic.') : (isVi ? 'Chưa tính giao thông thời gian thực.' : 'Live traffic is not included.')}{' '}
              {isVi ? 'Trạng thái' : 'Status'}: {routeData.status}{routeData.reason_code && ` (${routeData.reason_code})`}, cache {detailed.cache_status}.
            </p>
          </section>
        )}

        {insertionResult && (
          <section className="dir-block">
            <h2>{isVi ? 'Nếu ghé thêm điểm này' : 'If you add this stop'}</h2>
            <p>
              {isVi ? 'Đi thêm' : 'Extra travel'} {formatDurationSeconds(insertionResult.delta_travel_sec)}, {isVi ? 'chờ' : 'wait'} {formatDurationSeconds(insertionResult.wait_sec)}, {isVi ? 'tổng cộng trễ' : 'total delay'} <strong>{formatDurationSeconds(insertionResult.total_impact_sec)}</strong>.{' '}
              {insertionResult.downstream_feasible === true
                ? (isVi ? 'Vẫn kịp các chặng sau.' : 'Later legs still work.')
                : insertionResult.downstream_feasible === false
                  ? (isVi ? 'Không kịp các chặng sau.' : 'Later legs no longer work.')
                  : insertionResult.status}
            </p>
          </section>
        )}

        {corridorResult && (
          <section className="dir-block">
            <h2>{isVi ? 'Điểm ghé dọc đường' : 'Stops along the way'}</h2>
            {(corridorResult.candidates ?? []).length === 0
              ? <p>{isVi ? 'Không có điểm nào gần tuyến này.' : 'Nothing close to this route.'}</p>
              : <ul className="dir-stops">
                {corridorResult.candidates.map((c: any) => (
                  <li key={c.poi_id}>
                    <Link to={`/places/${encodeURIComponent(c.poi_id)}`}>{c.name}</Link>
                    <span>+{formatDurationSeconds(c.detour_duration_sec)}, {formatDistanceMeters(c.detour_distance_m)}</span>
                  </li>
                ))}
              </ul>}
          </section>
        )}

        {windowsResult && (
          <section className="dir-block">
            <h2>{isVi ? 'Đi lúc nào thì nhanh' : 'When to leave'}</h2>
            <ul className="dir-stops">
              {(windowsResult.candidates ?? []).map((w: any) => (
                <li key={w.departure_at}>
                  <strong>{String(w.departure_at).slice(11, 16)}</strong>
                  <span>{w.feasible ? formatDurationSeconds(w.total_travel_sec) : w.reason_code}</span>
                </li>
              ))}
            </ul>
            <p>{isVi ? 'Số liệu tham khảo, không phải cam kết.' : 'For reference, not a guarantee.'}</p>
          </section>
        )}

        {contextSnap && (
          <p className="dir-source">
            {isVi ? 'Thời tiết' : 'Weather'}: {contextSnap.weather?.temperature_c != null ? `${contextSnap.weather.temperature_c}°C` : contextSnap.status}.{' '}
            {isVi ? 'Giao thông' : 'Traffic'}: {contextSnap.traffic?.status ?? (isVi ? 'chưa rõ' : 'unknown')}.{' '}
            {isVi ? 'Ngập nước' : 'Flooding'}: {contextSnap.flood?.risk_state ?? (isVi ? 'chưa rõ' : 'unknown')}.
          </p>
        )}
      </div>
    </div>
  )
}
