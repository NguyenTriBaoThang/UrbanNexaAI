import { useCallback, useEffect, useMemo, useState } from 'react'
import { CircleMarker, MapContainer, Polygon, Popup } from 'react-leaflet'
import { GoongTileLayer } from './GoongTileLayer'
import 'leaflet/dist/leaflet.css'
import { DoorOpen, LocateFixed, Pause, Play } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, getRoutingContext } from '../../api/client'
import { useTranslation } from '../../i18n'
import { useSharedSelection } from '../../lib/sharedState'
import {
  comparePlanAgainstBaseline,
  computeReplanProposalDiff,
  evaluateJourneyCursor,
  isLegEstimated,
  MODE_ROUTE_STYLE,
  resolvePoiTargetEntrance,
  sanitizeMapText,
  type SynchronizedJourneyPlan,
  type TwinPOI,
} from '../../lib/digitalTwinEngine'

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
  geometry: {
    type: 'Polygon'
    coordinates: number[][][]
  }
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

const DEFAULT_BBOX = {
  minLat: 10.768,
  minLon: 106.688,
  maxLat: 10.792,
  maxLon: 106.712,
}

const TOP_5_DEMO_PLANS: SynchronizedJourneyPlan[] = [
  {
    itinerary_id: 'plan-heritage-walk-01',
    title: 'Trục Di sản Sài Gòn, Bến Thành',
    version: 1,
    catalog_version: 'v1',
    network_version: 'goong-hcmc-2026.12',
    estimated_cost_vnd: 380_000,
    return_deadline: '2026-12-20T17:30:00+07:00',
    stops: [
      {
        id: 'stop-1-cathedral',
        poi_id: 'exp-sai-gon-nha-tho-uc-ba-sai-gon',
        name: 'Nhà thờ Đức Bà & Công xã Paris',
        stop_type: 'poi_visit',
        entrance_id: 'ent-cathedral-square',
        entrance_label: 'Quảng trường Công xã Paris',
        latitude: 10.77945,
        longitude: 106.69925,
        arrival_at: '2026-12-20T08:30:00+07:00',
        start_at: '2026-12-20T08:30:00+07:00',
        departure_at: '2026-12-20T09:45:00+07:00',
        wait_duration_min: 0,
        cost_vnd: 0,
        is_mandatory: true,
      },
      {
        id: 'stop-2-palace',
        poi_id: 'poi-dinh-doc-lap',
        name: 'Dinh Độc Lập (Ca thuyết minh sáng)',
        stop_type: 'experience_slot',
        entrance_id: 'ent-palace-ticket-gate',
        entrance_label: 'Cổng chính 135 Nam Kỳ Khởi Nghĩa',
        latitude: 10.77785,
        longitude: 106.69632,
        arrival_at: '2026-12-20T10:00:00+07:00',
        start_at: '2026-12-20T10:15:00+07:00',
        departure_at: '2026-12-20T12:15:00+07:00',
        wait_duration_min: 15,
        cost_vnd: 160_000,
        is_mandatory: true,
        has_confirmed_booking: true,
      },
      {
        id: 'stop-3-market',
        poi_id: 'poi-cho-ben-thanh',
        name: 'Ẩm thực trưa Chợ Bến Thành',
        stop_type: 'poi_visit',
        entrance_id: 'ent-benthanh-south',
        entrance_label: 'Cổng Nam (Quách Thị Trang)',
        latitude: 10.77208,
        longitude: 106.69815,
        arrival_at: '2026-12-20T12:35:00+07:00',
        start_at: '2026-12-20T12:35:00+07:00',
        departure_at: '2026-12-20T14:00:00+07:00',
        wait_duration_min: 0,
        cost_vnd: 220_000,
        is_mandatory: false,
      },
      {
        id: 'stop-4-opera',
        poi_id: 'poi-nha-hat-thanh-pho',
        name: 'Nhà hát Thành phố & Phố đi bộ',
        stop_type: 'poi_visit',
        entrance_id: 'ent-opera-main',
        entrance_label: 'Sảnh chính Công trường Lam Sơn',
        latitude: 10.77656,
        longitude: 106.70312,
        arrival_at: '2026-12-20T14:20:00+07:00',
        start_at: '2026-12-20T14:20:00+07:00',
        departure_at: '2026-12-20T15:45:00+07:00',
        wait_duration_min: 0,
        cost_vnd: 0,
        is_mandatory: false,
      },
    ],
    legs: [
      {
        id: 'leg-1-cathedral-to-palace',
        from_stop_id: 'stop-1-cathedral',
        to_stop_id: 'stop-2-palace',
        mode: 'walking',
        departure_at: '2026-12-20T09:45:00+07:00',
        duration_sec: 900,
        distance_m: 640,
        status: 'ok',
        coordinates: [
          [10.77945, 106.69925],
          [10.77885, 106.6981],
          [10.7782, 106.69705],
          [10.77785, 106.69632],
        ],
      },
      {
        id: 'leg-2-palace-to-market',
        from_stop_id: 'stop-2-palace',
        to_stop_id: 'stop-3-market',
        mode: 'walking',
        departure_at: '2026-12-20T12:15:00+07:00',
        duration_sec: 1200,
        distance_m: 880,
        status: 'ok',
        coordinates: [
          [10.77785, 106.69632],
          [10.7758, 106.6974],
          [10.7738, 106.69805],
          [10.77208, 106.69815],
        ],
      },
      {
        id: 'leg-3-market-to-opera',
        from_stop_id: 'stop-3-market',
        to_stop_id: 'stop-4-opera',
        mode: 'motorbike',
        departure_at: '2026-12-20T14:00:00+07:00',
        duration_sec: 1200,
        distance_m: 1050,
        status: 'estimated',
        coordinates: [
          [10.77208, 106.69815],
          [10.7739, 106.7004],
          [10.7754, 106.702],
          [10.77656, 106.70312],
        ],
      },
    ],
  },
  {
    itinerary_id: 'plan-skydeck-sunset-02',
    title: 'Dinh Độc Lập, Hoàng hôn Skydeck Bitexco',
    version: 1,
    catalog_version: 'v1',
    network_version: 'goong-hcmc-2026.12',
    estimated_cost_vnd: 650_000,
    return_deadline: '2026-12-20T18:00:00+07:00',
    stops: [
      {
        id: 'p2-stop-1',
        poi_id: 'exp-sai-gon-nha-tho-uc-ba-sai-gon',
        name: 'Nhà thờ Đức Bà & Bưu điện',
        stop_type: 'poi_visit',
        entrance_id: 'ent-cathedral-square',
        latitude: 10.77945,
        longitude: 106.69925,
        arrival_at: '2026-12-20T09:00:00+07:00',
        start_at: '2026-12-20T09:00:00+07:00',
        departure_at: '2026-12-20T10:00:00+07:00',
        wait_duration_min: 0,
        cost_vnd: 0,
        is_mandatory: true,
      },
      {
        id: 'p2-stop-2',
        poi_id: 'poi-dinh-doc-lap',
        name: 'Dinh Độc Lập (Ca thuyết minh)',
        stop_type: 'experience_slot',
        entrance_id: 'ent-palace-ticket-gate',
        latitude: 10.77785,
        longitude: 106.69632,
        arrival_at: '2026-12-20T10:15:00+07:00',
        start_at: '2026-12-20T10:15:00+07:00',
        departure_at: '2026-12-20T12:15:00+07:00',
        wait_duration_min: 0,
        cost_vnd: 160_000,
        is_mandatory: true,
        has_confirmed_booking: true,
      },
      {
        id: 'p2-stop-3',
        poi_id: 'poi-bitexco',
        name: 'Đài quan sát Saigon Skydeck Bitexco',
        stop_type: 'experience_slot',
        entrance_id: 'ent-bitexco-skydeck',
        latitude: 10.77162,
        longitude: 106.70415,
        arrival_at: '2026-12-20T12:40:00+07:00',
        start_at: '2026-12-20T13:00:00+07:00',
        departure_at: '2026-12-20T15:00:00+07:00',
        wait_duration_min: 20,
        cost_vnd: 490_000,
        is_mandatory: false,
      },
    ],
    legs: [
      {
        id: 'p2-leg-1',
        from_stop_id: 'p2-stop-1',
        to_stop_id: 'p2-stop-2',
        mode: 'walking',
        departure_at: '2026-12-20T10:00:00+07:00',
        duration_sec: 900,
        distance_m: 640,
        status: 'ok',
        coordinates: [
          [10.77945, 106.69925],
          [10.7785, 106.6976],
          [10.77785, 106.69632],
        ],
      },
      {
        id: 'p2-leg-2',
        from_stop_id: 'p2-stop-2',
        to_stop_id: 'p2-stop-3',
        mode: 'car',
        departure_at: '2026-12-20T12:15:00+07:00',
        duration_sec: 1500,
        distance_m: 1450,
        status: 'ok',
        coordinates: [
          [10.77785, 106.69632],
          [10.7755, 106.6995],
          [10.7732, 106.7022],
          [10.77162, 106.70415],
        ],
      },
    ],
  },
  {
    itinerary_id: 'plan-tan-dinh-coffee-03',
    title: 'Cà phê Hẻm Tân Định, Kiến trúc Cổ',
    version: 1,
    catalog_version: 'v1',
    network_version: 'goong-hcmc-2026.12',
    estimated_cost_vnd: 250_000,
    return_deadline: '2026-12-20T16:30:00+07:00',
    stops: [
      {
        id: 'p3-stop-1',
        poi_id: 'poi-tan-dinh',
        name: 'Nhà thờ Tân Định & Cà phê Hẻm',
        stop_type: 'poi_visit',
        entrance_id: null,
        latitude: 10.789,
        longitude: 106.6908,
        arrival_at: '2026-12-20T08:30:00+07:00',
        start_at: '2026-12-20T08:30:00+07:00',
        departure_at: '2026-12-20T10:00:00+07:00',
        wait_duration_min: 0,
        cost_vnd: 90_000,
        is_mandatory: false,
      },
      {
        id: 'p3-stop-2',
        poi_id: 'poi-dinh-doc-lap',
        name: 'Dinh Độc Lập',
        stop_type: 'experience_slot',
        entrance_id: 'ent-palace-ticket-gate',
        latitude: 10.77785,
        longitude: 106.69632,
        arrival_at: '2026-12-20T10:20:00+07:00',
        start_at: '2026-12-20T10:30:00+07:00',
        departure_at: '2026-12-20T12:15:00+07:00',
        wait_duration_min: 10,
        cost_vnd: 160_000,
        is_mandatory: true,
        has_confirmed_booking: true,
      },
    ],
    legs: [
      {
        id: 'p3-leg-1',
        from_stop_id: 'p3-stop-1',
        to_stop_id: 'p3-stop-2',
        mode: 'motorbike',
        departure_at: '2026-12-20T10:00:00+07:00',
        duration_sec: 1200,
        distance_m: 1620,
        status: 'ok',
        coordinates: [
          [10.789, 106.6908],
          [10.7845, 106.6935],
          [10.77785, 106.69632],
        ],
      },
    ],
  },
  {
    itinerary_id: 'plan-rain-indoor-04',
    title: 'Lộ trình Trong nhà Tránh mưa Chiều',
    version: 1,
    catalog_version: 'v1',
    network_version: 'goong-hcmc-2026.12',
    estimated_cost_vnd: 410_000,
    return_deadline: '2026-12-20T17:00:00+07:00',
    stops: [
      {
        id: 'p4-stop-1',
        poi_id: 'poi-dinh-doc-lap',
        name: 'Dinh Độc Lập (Ca thuyết minh đã đặt)',
        stop_type: 'experience_slot',
        entrance_id: 'ent-palace-ticket-gate',
        latitude: 10.77785,
        longitude: 106.69632,
        arrival_at: '2026-12-20T10:00:00+07:00',
        start_at: '2026-12-20T10:15:00+07:00',
        departure_at: '2026-12-20T12:15:00+07:00',
        wait_duration_min: 15,
        cost_vnd: 160_000,
        is_mandatory: true,
        has_confirmed_booking: true,
      },
      {
        id: 'p4-stop-2',
        poi_id: 'poi-nha-hat-thanh-pho',
        name: 'Tham quan Kiến trúc Nhà hát Thành phố (Trong nhà)',
        stop_type: 'poi_visit',
        entrance_id: 'ent-opera-main',
        latitude: 10.77656,
        longitude: 106.70312,
        arrival_at: '2026-12-20T12:35:00+07:00',
        start_at: '2026-12-20T12:35:00+07:00',
        departure_at: '2026-12-20T14:30:00+07:00',
        wait_duration_min: 0,
        cost_vnd: 250_000,
        is_mandatory: false,
      },
    ],
    legs: [
      {
        id: 'p4-leg-1',
        from_stop_id: 'p4-stop-1',
        to_stop_id: 'p4-stop-2',
        mode: 'car',
        departure_at: '2026-12-20T12:15:00+07:00',
        duration_sec: 1200,
        distance_m: 1100,
        status: 'ok',
        coordinates: [
          [10.77785, 106.69632],
          [10.7772, 106.6998],
          [10.77656, 106.70312],
        ],
      },
    ],
  },
  {
    itinerary_id: 'plan-budget-walk-05',
    title: 'Đi bộ Tiết kiệm Quanh Trung tâm',
    version: 1,
    catalog_version: 'v1',
    network_version: 'goong-hcmc-2026.12',
    estimated_cost_vnd: 160_000,
    return_deadline: '2026-12-20T15:30:00+07:00',
    stops: [
      {
        id: 'p5-stop-1',
        poi_id: 'exp-sai-gon-nha-tho-uc-ba-sai-gon',
        name: 'Nhà thờ Đức Bà Sài Gòn',
        stop_type: 'poi_visit',
        entrance_id: 'ent-cathedral-square',
        latitude: 10.77945,
        longitude: 106.69925,
        arrival_at: '2026-12-20T09:00:00+07:00',
        start_at: '2026-12-20T09:00:00+07:00',
        departure_at: '2026-12-20T09:50:00+07:00',
        wait_duration_min: 0,
        cost_vnd: 0,
        is_mandatory: true,
      },
      {
        id: 'p5-stop-2',
        poi_id: 'poi-dinh-doc-lap',
        name: 'Dinh Độc Lập',
        stop_type: 'experience_slot',
        entrance_id: 'ent-palace-ticket-gate',
        latitude: 10.77785,
        longitude: 106.69632,
        arrival_at: '2026-12-20T10:05:00+07:00',
        start_at: '2026-12-20T10:15:00+07:00',
        departure_at: '2026-12-20T12:15:00+07:00',
        wait_duration_min: 10,
        cost_vnd: 160_000,
        is_mandatory: true,
        has_confirmed_booking: true,
      },
    ],
    legs: [
      {
        id: 'p5-leg-1',
        from_stop_id: 'p5-stop-1',
        to_stop_id: 'p5-stop-2',
        mode: 'walking',
        departure_at: '2026-12-20T09:50:00+07:00',
        duration_sec: 900,
        distance_m: 640,
        status: 'ok',
        coordinates: [
          [10.77945, 106.69925],
          [10.7785, 106.6976],
          [10.77785, 106.69632],
        ],
      },
    ],
  },
]

function minutesToIso(minFromMidnight: number): string {
  const hh = String(Math.floor(minFromMidnight / 60)).padStart(2, '0')
  const mm = String(minFromMidnight % 60).padStart(2, '0')
  return `2026-12-20T${hh}:${mm}:00+07:00`
}

function formatClock(iso: string): string {
  const match = /T(\d{2}:\d{2})/.exec(iso)
  return match ? match[1] : iso
}

export function DigitalTwinWorkspace({
  render3DCanvas,
  onSelectLandmarkModel,
}: {
  render3DCanvas: () => React.ReactNode
  onSelectLandmarkModel?: (glbId: string) => void
}) {
  const {
    selection,
    selectPOI,
    selectEntrance,
    selectPlan,
    selectLeg,
    setCursorTime,
    setMapMode,
  } = useSharedSelection()

  const [reducedMotion, setReducedMotion] = useState(() =>
    typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches,
  )
  const [mobilePane, setMobilePane] = useState<'map' | 'timeline'>('map')

  // Scene state from `/api/digital-twin/scene`
  const [catalogVersion, setCatalogVersion] = useState('v1')
  const [loadedVersion, setLoadedVersion] = useState('v1')
  const [footprints, setFootprints] = useState<FootprintFeature[]>([])
  const [pois, setPois] = useState<TwinPOI[]>([])
  const [h3Cells, setH3Cells] = useState<PublicH3Cell[]>([])
  const [showFootprints, setShowFootprints] = useState(false)
  const [showH3Overlay, setShowH3Overlay] = useState(false)
  const [h3Opacity, setH3Opacity] = useState(0.26)
  const [showContextLayer, setShowContextLayer] = useState(true)
  const [routingContext, setRoutingContext] = useState<RoutingContextPayload | null>(null)
  const { locale } = useTranslation()
  const vi = locale === 'vi'
  const weather = routingContext?.weather
  const weatherLabel = [
    typeof weather?.temperature_c === 'number' && weather.temperature_c + ' °C',
    typeof weather?.precipitation_mm === 'number' && (vi ? 'Mưa ' : 'Rain ') + weather.precipitation_mm + ' mm',
  ].filter(Boolean).join(', ')
  const flood = routingContext?.flood

  const [searchText, setSearchText] = useState('')

  // Consent-gated GPS
  const [gpsAskModal, setGpsAskModal] = useState(false)
  const [userGps, setUserGps] = useState<[number, number] | null>(null)
  const [gpsNote, setGpsNote] = useState('')

  // Journey synchronization, playback & replan proposal
  const [sliderMinutes, setSliderMinutes] = useState(12 * 60) // 12:00 default check!
  const [isPlaying, setIsPlaying] = useState(false)
  const [proposedReplanId, setProposedReplanId] = useState<string | null>(null)
  const [staleSimulated, setStaleSimulated] = useState(false)

  const activeMode = reducedMotion ? '2d' : selection.mapMode
  const activePlanId = selection.selectedPlanId || TOP_5_DEMO_PLANS[0].itinerary_id
  const activePlan = useMemo(
    () => TOP_5_DEMO_PLANS.find((p) => p.itinerary_id === activePlanId) ?? TOP_5_DEMO_PLANS[0],
    [activePlanId],
  )
  const baselinePlan = TOP_5_DEMO_PLANS[0]
  const proposedPlan = useMemo(
    () => (proposedReplanId ? TOP_5_DEMO_PLANS.find((p) => p.itinerary_id === proposedReplanId) ?? null : null),
    [proposedReplanId],
  )

  const fetchScene = useCallback(async () => {
    try {
      const bboxStr = `${DEFAULT_BBOX.minLat},${DEFAULT_BBOX.minLon},${DEFAULT_BBOX.maxLat},${DEFAULT_BBOX.maxLon}`
      const { data } = await api.get<{
        catalog_version: string
        footprints: { features: FootprintFeature[] }
        pois: TwinPOI[]
        h3_cells: PublicH3Cell[]
      }>('/digital-twin/scene', {
        params: { bbox: bboxStr, zoom: 15.6, page: 1, page_size: 80, include_h3: showH3Overlay },
      })
      setCatalogVersion(data.catalog_version)
      setLoadedVersion(data.catalog_version)
      setFootprints(data.footprints?.features || [])
      setPois(data.pois || [])
      setH3Cells(data.h3_cells || [])
      setStaleSimulated(false)
    } catch {
      // Graceful offline fallback keeps timeline and 2D/3D canvas operable
    }
  }, [showH3Overlay])

  useEffect(() => {
    void fetchScene()
  }, [fetchScene])

  useEffect(() => {
    if (!showContextLayer) return
    let current = true
    void getRoutingContext(10.7769, 106.7009)
      .then(data => { if (current) setRoutingContext(data) })
      .catch(() => { if (current) setRoutingContext({ status: 'unknown' }) })
    return () => { current = false }
  }, [showContextLayer])

  // Sync sliderMinutes -> sharedSelectionStore.cursorTime without feedback loops
  useEffect(() => {
    const nextIso = minutesToIso(sliderMinutes)
    if (selection.cursorTime !== nextIso) {
      setCursorTime(nextIso)
    }
  }, [sliderMinutes, selection.cursorTime, setCursorTime])

  // Ensure initial plan is registered in sharedSelectionStore
  useEffect(() => {
    if (!selection.selectedPlanId) {
      selectPlan(TOP_5_DEMO_PLANS[0].itinerary_id, TOP_5_DEMO_PLANS[0].version)
    }
  }, [selection.selectedPlanId, selectPlan])

  useEffect(() => {
    if (!isPlaying) return
    const timer = window.setInterval(() => {
      setSliderMinutes((prev) => {
        if (prev >= 16 * 60) {
          setIsPlaying(false)
          return 8 * 60 + 30
        }
        return prev + 5
      })
    }, 650)
    return () => window.clearInterval(timer)
  }, [isPlaying])

  const cursorIso = selection.cursorTime || minutesToIso(sliderMinutes)
  const cursorSnap = useMemo(() => evaluateJourneyCursor(activePlan, cursorIso), [activePlan, cursorIso])
  const planDiff = useMemo(() => comparePlanAgainstBaseline(baselinePlan, activePlan), [activePlan, baselinePlan])
  const replanDiff = useMemo(
    () => (proposedPlan ? computeReplanProposalDiff(activePlan, proposedPlan, cursorIso) : null),
    [activePlan, cursorIso, proposedPlan],
  )

  const selectedPoiObj = useMemo(
    () => pois.find((p) => p.id === selection.selectedPOIId) ?? null,
    [pois, selection.selectedPOIId],
  )

  const filteredPois = useMemo(() => {
    const q = searchText.trim().toLowerCase()
    if (!q) return pois
    return pois.filter(
      (p) => p.name.toLowerCase().includes(q) || p.category.toLowerCase().includes(q) || (p.address || '').toLowerCase().includes(q),
    )
  }, [pois, searchText])

  const handleConfirmGps = () => {
    setGpsAskModal(false)
    if (!navigator.geolocation) {
      setGpsNote('Trình duyệt không hỗ trợ định vị GPS.')
      return
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setUserGps([pos.coords.latitude, pos.coords.longitude])
        setGpsNote(`Đã định vị: ${pos.coords.latitude.toFixed(4)}, ${pos.coords.longitude.toFixed(4)}`)
      },
      () => {
        setGpsNote('Không lấy được vị trí GPS. Bạn vẫn xem bản đồ và chọn cổng bình thường.')
      },
      { timeout: 6000 },
    )
  }

  const isCatalogStale = staleSimulated || catalogVersion !== loadedVersion || Boolean(activePlan.catalog_stale)

  return (
    <div className="twin">
      {isCatalogStale && (
        <div role="status" className="twin-note">
          {vi ? 'Lối vào hoặc danh mục vừa được cập nhật.' : 'Entrances or the catalog were just updated.'}{' '}
          <button type="button" className="link-btn" onClick={() => void fetchScene()}>{vi ? 'Tải lại dữ liệu' : 'Reload data'}</button>
        </div>
      )}

      <div className="twin-bar" role="toolbar" aria-label={vi ? 'Điều khiển bản đồ' : 'Map controls'}>
        <div className="segmented-control">
          <button type="button" className={`seg-btn ${activeMode === '3d' ? 'seg-active' : ''}`} aria-pressed={activeMode === '3d'} disabled={reducedMotion} onClick={() => setMapMode('3d')}>3D</button>
          <button type="button" className={`seg-btn ${activeMode === '2d' ? 'seg-active' : ''}`} aria-pressed={activeMode === '2d'} onClick={() => setMapMode('2d')}>2D</button>
        </div>
        {activeMode === '2d' && (
          <>
            <input
              type="search"
              aria-label={vi ? 'Tìm địa điểm trên bản đồ' : 'Find a place on the map'}
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder={vi ? 'Tìm địa điểm' : 'Find a place'}
            />
            <button type="button" className="chip" aria-pressed={showFootprints} onClick={() => setShowFootprints((v) => !v)}>{vi ? 'Khối nhà' : 'Buildings'}</button>
            <button type="button" className="chip" aria-pressed={showH3Overlay} onClick={() => setShowH3Overlay((v) => !v)}>{vi ? 'Mật độ địa điểm' : 'Place density'}</button>
            {showH3Overlay && (
              <input type="range" className="accent-plate" aria-label={vi ? 'Độ đậm của lớp mật độ' : 'Density layer opacity'} min={0.1} max={0.65} step={0.05} value={h3Opacity} onChange={(e) => setH3Opacity(Number(e.target.value))} />
            )}
          </>
        )}
        <button type="button" className="chip" aria-pressed={showContextLayer} onClick={() => setShowContextLayer((v) => !v)}>{vi ? 'Thời tiết' : 'Weather'}</button>
        <button type="button" className="chip" onClick={() => setGpsAskModal(true)}><LocateFixed size={16} aria-hidden="true" /> {vi ? 'Vị trí của tôi' : 'My location'}</button>
        <button type="button" className="chip" aria-pressed={reducedMotion} onClick={() => setReducedMotion((v) => !v)}>{vi ? 'Giảm hiệu ứng' : 'Less motion'}</button>
        <div className="segmented-control twin-pane-switch">
          <button type="button" className={`seg-btn ${mobilePane === 'map' ? 'seg-active' : ''}`} aria-pressed={mobilePane === 'map'} onClick={() => setMobilePane('map')}>{vi ? 'Bản đồ' : 'Map'}</button>
          <button type="button" className={`seg-btn ${mobilePane === 'timeline' ? 'seg-active' : ''}`} aria-pressed={mobilePane === 'timeline'} onClick={() => setMobilePane('timeline')}>{vi ? 'Hành trình' : 'Journey'}</button>
        </div>
      </div>

      {(gpsNote || (showContextLayer && routingContext)) && (
        <p className="twin-note is-info" role="status">
          {showContextLayer && routingContext && (
            <>
              {weatherLabel || (vi ? 'Chưa có dữ liệu thời tiết' : 'Weather unavailable')}.{' '}
              {flood?.status === 'ok' && flood.risk_state && flood.risk_state !== 'unknown' && <>{vi ? 'Mức ngập dự báo' : 'Flood risk'}: {sanitizeMapText(flood.risk_state)}. </>}
              {routingContext.source && <>{vi ? 'Nguồn' : 'Source'}: {vi ? sanitizeMapText(routingContext.source).replace('model forecast, not live road sensor', 'dự báo, không đo trực tiếp') : sanitizeMapText(routingContext.source)}. </>}
              {routingContext.observed_at && <>{vi ? 'Cập nhật' : 'Observed'}: {new Date(routingContext.observed_at).toLocaleTimeString(vi ? 'vi-VN' : 'en-GB', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit' })}. </>}
              {routingContext.status === 'stale' && <strong>{vi ? 'Dữ liệu đã cũ. ' : 'Outdated data. '}</strong>}
            </>
          )}
          {gpsNote && sanitizeMapText(gpsNote)}
        </p>
      )}

      {gpsAskModal && (
        <div role="dialog" aria-modal="true" aria-labelledby="twin-gps-title" className="twin-dialog" onKeyDown={(e) => { if (e.key === 'Escape') setGpsAskModal(false) }}>
          <div>
            <h2 id="twin-gps-title">{vi ? 'Dùng vị trí hiện tại?' : 'Use your current location?'}</h2>
            <p>{vi
              ? 'Trình duyệt đọc vị trí một lần để hiện bạn trên bản đồ. Vị trí không được lưu lại.'
              : 'Your browser reads the position once to show you on the map. It is not stored.'}</p>
            <button type="button" autoFocus className="btn-plate" onClick={handleConfirmGps}>{vi ? 'Đồng ý' : 'Allow'}</button>
            <button type="button" className="btn-line" onClick={() => setGpsAskModal(false)}>{vi ? 'Không dùng' : 'Not now'}</button>
          </div>
        </div>
      )}

      <div className="twin-split" data-pane={mobilePane}>
        <div className="twin-map">
          {activeMode === '3d' ? render3DCanvas() : (
              <MapContainer center={[10.7765, 106.6995]} zoom={15} className="h-full twin-canvas w-full z-0">
                <GoongTileLayer styleKey="streets" />

                {/* Public H3 Overlay (never shows private/draft counts) */}
                {showH3Overlay &&
                  h3Cells.map((cell) => {
                    const ring = (cell.boundary_geojson.coordinates[0] || []).map(
                      ([lon, lat]) => [lat, lon] as [number, number],
                    )
                    return (
                      <Polygon
                        key={cell.h3_cell}
                        positions={ring}
                        pathOptions={{
                          color: '#2a639c',
                          weight: 1.5,
                          fillColor: '#2a639c',
                          fillOpacity: h3Opacity,
                        }}
                      >
                        <Popup>
                          <div className="text-xs text-ink">
                                                        <p>{cell.published_poi_count} {vi ? 'địa điểm trong ô này' : 'places in this cell'}</p>
                          </div>
                        </Popup>
                      </Polygon>
                    )
                  })}

                {/* Building Footprints Layer (honestly flagging estimated height) */}
                {showFootprints &&
                  footprints.map((fp) => {
                    const ring = (fp.geometry.coordinates[0] || []).map(
                      ([lon, lat]) => [lat, lon] as [number, number],
                    )
                    const isSel = fp.properties.poi_id === selection.selectedPOIId
                    return (
                      <Polygon
                        key={fp.id}
                        positions={ring}
                        pathOptions={{
                          color: '#2a639c',
                          weight: isSel ? 3 : 1.8,
                          fillColor: fp.properties.height_estimated ? '#9fb0c0' : '#2a639c',
                          fillOpacity: isSel ? 0.45 : 0.25,
                        }}
                        eventHandlers={{
                          click: () => {
                            const matched = pois.find((p) => p.id === fp.properties.poi_id)
                            const gate = matched ? resolvePoiTargetEntrance(matched) : null
                            selectPOI(fp.properties.poi_id, gate?.entranceId ?? null)
                            if (fp.properties.glb_id && onSelectLandmarkModel) {
                              onSelectLandmarkModel(fp.properties.glb_id)
                            }
                          },
                        }}
                      >
                        <Popup>
                          <div className="space-y-1 text-xs text-ink">
                            <p className="font-bold">{sanitizeMapText(fp.properties.poi_name || 'Khối công trình')}</p>
                            <p>
                              Chiều cao:{' '}
                              <strong>
                                {fp.properties.render_height_m} m{' '}
                                {fp.properties.height_estimated ? '(Ước tính từ số tầng)' : '(Đo đạc thực tế)'}
                              </strong>
                            </p>
                            <p className="text-muted">Nguồn: {sanitizeMapText(fp.properties.source_ref)}</p>
                          </div>
                        </Popup>
                      </Polygon>
                    )
                  })}

                {/* POIs & Priority Entrance Markers */}
                {filteredPois.slice(0, 60).map((poi) => {
                  const target = resolvePoiTargetEntrance(poi, selection.selectedPOIId === poi.id ? selection.selectedEntranceId : null)
                  const isSelected = selection.selectedPOIId === poi.id
                  return (
                    <CircleMarker
                      key={poi.id}
                      center={[target.latitude, target.longitude]}
                      radius={isSelected ? 9 : 6}
                      pathOptions={{
                        color: isSelected ? '#111a24' : '#ffffff',
                        weight: 2,
                        fillColor: isSelected ? '#ecc37c' : '#2a639c',
                        fillOpacity: 0.95,
                      }}
                      eventHandlers={{
                        click: () => selectPOI(poi.id, target.entranceId),
                      }}
                    >
                      <Popup>
                        <div className="space-y-1 text-xs text-ink">
                          <p className="font-bold">{sanitizeMapText(poi.name)}</p>
                          <p className="text-muted">
                            Cổng đích: <strong>{sanitizeMapText(target.label)}</strong>
                          </p>
                          <p className="text-muted">
                            Giờ mở cửa: {sanitizeMapText(poi.opening_hours || 'Chưa rõ')}
                          </p>
                          <Link to={`/places/${poi.id}`} className="inline-block font-semibold text-accent underline">
                            {vi ? 'Xem trang địa điểm' : 'Open place page'}
                          </Link>
                        </div>
                      </Popup>
                    </CircleMarker>
                  )
                })}

                {userGps && (
                  <CircleMarker
                    center={userGps}
                    radius={8}
                    pathOptions={{ color: '#ffffff', weight: 2, fillColor: '#2563eb', fillOpacity: 1 }}
                  />
                )}
              </MapContainer>
          )}
        </div>

        <aside className="twin-side" aria-label={vi ? 'Hành trình theo giờ' : 'Journey by time'}>
          {selectedPoiObj && (
            <section>
              <h2>{selectedPoiObj.name}</h2>
              <p>{selectedPoiObj.address || (vi ? 'Chưa có địa chỉ' : 'No address yet')}</p>
              <p>
                {vi ? 'Giờ mở cửa' : 'Opening hours'}: {selectedPoiObj.opening_hours || (vi ? 'chưa rõ' : 'unknown')}
                {selectedPoiObj.min_price_vnd != null && <>, {vi ? 'giá từ' : 'from'} {selectedPoiObj.min_price_vnd.toLocaleString('vi-VN')} ₫</>}
              </p>
              {selectedPoiObj.entrances.length > 0 && (
                <div className="twin-gates" role="group" aria-label={vi ? 'Chọn lối vào' : 'Choose an entrance'}>
                  {selectedPoiObj.entrances.map((ent) => (
                    <button key={ent.id} type="button" className="chip" onClick={() => selectEntrance(ent.id)}
                      aria-pressed={selection.selectedEntranceId === ent.id || (!selection.selectedEntranceId && ent.is_primary)}>
                      <DoorOpen size={16} aria-hidden="true" /> {ent.label}
                    </button>
                  ))}
                </div>
              )}
              <Link to={`/places/${selectedPoiObj.id}`}>{vi ? 'Xem trang địa điểm' : 'Open place page'}</Link>
            </section>
          )}

          <section>
            <h2>{vi ? 'Hành trình mẫu' : 'Sample journeys'}</h2>
            <p>
              {vi ? 'Giờ và chi phí chỉ để minh họa.' : 'Times and costs are illustrative.'}{' '}
              <Link to="/planner">{vi ? 'Lập lịch thật' : 'Plan a real trip'}</Link>
            </p>
            <div className="twin-plans">
              {TOP_5_DEMO_PLANS.map((plan) => (
                <button key={plan.itinerary_id} type="button" aria-pressed={plan.itinerary_id === activePlan.itinerary_id}
                  onClick={() => {
                    setProposedReplanId(null)
                    selectPlan(plan.itinerary_id, plan.version)
                  }}>
                  <span>{plan.title}</span>
                  <span>{plan.estimated_cost_vnd.toLocaleString('vi-VN')} ₫</span>
                </button>
              ))}
            </div>
            {activePlan.itinerary_id !== baselinePlan.itinerary_id && (
              <p>
                {vi ? 'So với hành trình đầu' : 'Against the first journey'}: {planDiff.costDeltaVnd >= 0 ? '+' : ''}{planDiff.costDeltaVnd.toLocaleString('vi-VN')} ₫, {vi ? 'di chuyển' : 'travel'} {planDiff.travelDeltaMin >= 0 ? '+' : ''}{planDiff.travelDeltaMin} {vi ? 'phút' : 'min'}.{' '}
                {!planDiff.mandatoryPreserved && (vi ? 'Có điểm bắt buộc bị thay đổi.' : 'Some required stops change.')}
              </p>
            )}
          </section>

          <section>
            <div className="twin-clock">
              <time>{formatClock(cursorIso)}</time>
              <button type="button" className="btn-line btn-sm" onClick={() => setIsPlaying((v) => !v)}>
                {isPlaying ? <Pause size={16} aria-hidden="true" /> : <Play size={16} aria-hidden="true" />}
                {isPlaying ? (vi ? 'Dừng' : 'Pause') : (vi ? 'Chạy theo giờ' : 'Play the day')}
              </button>
            </div>
            <input
              type="range"
              className="accent-plate"
              aria-label={vi ? 'Giờ trong ngày' : 'Time of day'}
              aria-valuetext={formatClock(cursorIso)}
              min={8 * 60}
              max={16 * 60 + 30}
              step={5}
              value={sliderMinutes}
              onChange={(e) => {
                setIsPlaying(false)
                setSliderMinutes(Number(e.target.value))
              }}
            />
            <p>{cursorSnap.statusLabelVi}{cursorSnap.isEstimatedPosition && (vi ? ' (vị trí ước tính)' : ' (estimated position)')}</p>
          </section>

          <section>
            <ol className="route-line">
              {activePlan.stops.map((stop, idx) => {
                const nextLeg = activePlan.legs[idx]
                const legActive = nextLeg && (selection.selectedLegId === nextLeg.id || cursorSnap.activeLegId === nextLeg.id)
                return (
                  <li key={stop.id} className={`is-stop ${cursorSnap.activeStopId === stop.id ? 'is-now' : ''} ${cursorSnap.completedStopIds.includes(stop.id) ? 'is-done' : ''}`}>
                    <button type="button" onClick={() => selectPOI(stop.poi_id, stop.entrance_id)}>
                      <time>{formatClock(stop.arrival_at)} – {formatClock(stop.departure_at)}</time>
                      <strong>{stop.name}</strong>
                      <span>
                        {[
                          stop.entrance_label,
                          `${stop.cost_vnd.toLocaleString('vi-VN')} ₫`,
                          stop.wait_duration_min > 0 && `${vi ? 'chờ' : 'wait'} ${stop.wait_duration_min} ${vi ? 'phút' : 'min'}`,
                          stop.has_confirmed_booking && (vi ? 'đã đặt chỗ' : 'booked'),
                          stop.is_mandatory && (vi ? 'bắt buộc' : 'required'),
                        ].filter(Boolean).join(', ')}
                      </span>
                    </button>
                    {nextLeg && (
                      <button type="button" className={`twin-leg ${legActive ? 'is-active' : ''}`} onClick={() => selectLeg(nextLeg.id)}>
                        {[
                          MODE_ROUTE_STYLE[nextLeg.mode]?.labelVi ?? nextLeg.mode,
                          nextLeg.distance_m != null && `${nextLeg.distance_m} m`,
                          nextLeg.duration_sec != null && `${Math.round(nextLeg.duration_sec / 60)} ${vi ? 'phút' : 'min'}`,
                          isLegEstimated(nextLeg) && (vi ? 'ước tính' : 'estimated'),
                        ].filter(Boolean).join(', ')}
                      </button>
                    )}
                  </li>
                )
              })}
            </ol>
            <p>{vi ? 'Kết thúc trước' : 'Finish by'} {formatClock(activePlan.return_deadline)}</p>
          </section>

          <section>
            <h3>{vi ? 'Trời mưa hoặc trễ giờ' : 'Rain or running late'}</h3>
            {proposedPlan && replanDiff ? (
              <>
                <p><strong>{proposedPlan.title}</strong></p>
                <p>
                  {replanDiff.allBookedPreserved
                    ? (vi ? 'Giữ nguyên các ca đã đặt.' : 'Booked sessions stay as they are.')
                    : (vi ? 'Có ca đã đặt cần kiểm tra lại.' : 'Some booked sessions need checking.')}{' '}
                  {replanDiff.droppedOptionalStops.length > 0 && <>{vi ? 'Bỏ' : 'Drops'}: {replanDiff.droppedOptionalStops.map((s) => s.name).join(', ')}.</>}
                </p>
                <div className="twin-gates">
                  <button type="button" className="btn-plate btn-sm" onClick={() => {
                    selectPlan(proposedPlan.itinerary_id, proposedPlan.version)
                    setProposedReplanId(null)
                  }}>{vi ? 'Đổi sang lịch này' : 'Switch to this'}</button>
                  <button type="button" className="btn-line btn-sm" onClick={() => setProposedReplanId(null)}>{vi ? 'Giữ lịch cũ' : 'Keep current'}</button>
                </div>
              </>
            ) : (
              <button type="button" className="btn-line btn-sm" onClick={() => setProposedReplanId('plan-rain-indoor-04')}>{vi ? 'Xem lịch tránh mưa' : 'See a rainy-day plan'}</button>
            )}
            {import.meta.env.DEV && <button type="button" className="link-btn" onClick={() => setStaleSimulated(true)}>DEV: stale</button>}
          </section>
        </aside>
      </div>
    </div>
  )
}
