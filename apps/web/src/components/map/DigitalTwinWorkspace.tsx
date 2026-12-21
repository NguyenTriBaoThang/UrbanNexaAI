import { useCallback, useEffect, useMemo, useState } from 'react'
import { CircleMarker, MapContainer, Polygon, Polyline, Popup, TileLayer } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import {
  AlertTriangle,
  Box,
  CalendarClock,
  CheckCircle2,
  CloudRain,
  Compass,
  DoorOpen,
  Hexagon,
  Layers,
  LocateFixed,
  Map as MapIcon,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Route,
  Sparkles,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { useSharedSelection } from '../../lib/sharedState'
import {
  comparePlanAgainstBaseline,
  computeReplanProposalDiff,
  evaluateJourneyCursor,
  isLegEstimated,
  MODE_ROUTE_STYLE,
  resolvePoiTargetEntrance,
  sanitizeMapText,
  shouldRenderLegLine,
  shouldStreamGlbAsset,
  type SynchronizedJourneyPlan,
  type TwinAsset,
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
  weather_summary?: string
  rain_mm?: number | null
  flood_risk_level?: string
  traffic_profile?: string
  source?: string
  observed_at?: string
  is_stale?: boolean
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
    title: 'Phương án 1 · Trục Di sản Sài Gòn – Bến Thành',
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
    title: 'Phương án 2 · Dinh Độc Lập – Hoàng hôn Skydeck Bitexco',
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
    title: 'Phương án 3 · Cà phê Hẻm Tân Định – Kiến trúc Cổ',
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
    title: 'Phương án 4 · Lộ trình Trong nhà Tránh mưa Chiều',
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
    title: 'Phương án 5 · Đi bộ Tiết kiệm Quanh Trung tâm',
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
  const [assets, setAssets] = useState<TwinAsset[]>([])
  const [footprints, setFootprints] = useState<FootprintFeature[]>([])
  const [pois, setPois] = useState<TwinPOI[]>([])
  const [h3Cells, setH3Cells] = useState<PublicH3Cell[]>([])
  const [showFootprints, setShowFootprints] = useState(true)
  const [showH3Overlay, setShowH3Overlay] = useState(false)
  const [h3Opacity, setH3Opacity] = useState(0.26)
  const [showContextLayer, setShowContextLayer] = useState(true)
  const [routingContext, setRoutingContext] = useState<RoutingContextPayload | null>(null)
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
        assets: TwinAsset[]
        footprints: { features: FootprintFeature[] }
        pois: TwinPOI[]
        h3_cells: PublicH3Cell[]
      }>('/digital-twin/scene', {
        params: { bbox: bboxStr, zoom: 15.6, page: 1, page_size: 80, include_h3: showH3Overlay },
      })
      setCatalogVersion(data.catalog_version)
      setLoadedVersion(data.catalog_version)
      setAssets(data.assets || [])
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
    api
      .get<RoutingContextPayload>('/routing/context', { params: { lat: 10.7769, lon: 106.7009 } })
      .then(({ data }) => setRoutingContext(data))
      .catch(() =>
        setRoutingContext({
          weather_summary: 'Chưa kết nối nguồn thời tiết trực tuyến',
          is_stale: true,
          source: 'offline_fallback',
        }),
      )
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

  const eligibleGlbCount = useMemo(
    () =>
      assets.filter((a) =>
        shouldStreamGlbAsset(
          a,
          { ...DEFAULT_BBOX, zoom: 15.6 },
          { mapMode: activeMode, reducedMotion },
        ),
      ).length,
    [activeMode, assets, reducedMotion],
  )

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
        setGpsNote('Không lấy được vị trí GPS — bạn vẫn xem bản đồ và chọn cổng bình thường.')
      },
      { timeout: 6000 },
    )
  }

  const isCatalogStale = staleSimulated || catalogVersion !== loadedVersion || Boolean(activePlan.catalog_stale)

  return (
    <div className="flex flex-col bg-slate-950 text-slate-100">
      {/* Stale Catalog / Route Invalidation Banner */}
      {isCatalogStale && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 border-b border-amber-500/40 bg-amber-950/80 px-4 py-2.5 text-xs text-amber-200"
        >
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
            <span>
              Dữ liệu cổng tiếp cận hoặc phiên bản danh mục vừa được quản trị viên cập nhật. Vui lòng làm mới để đồng bộ tuyến đường chính xác.
            </span>
          </div>
          <button
            type="button"
            onClick={() => void fetchScene()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-400 px-3 py-1 font-bold text-slate-950 hover:bg-amber-300"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Làm mới phiên bản ({catalogVersion})
          </button>
        </div>
      )}

      {/* Control Bar: 2D/3D Mode Adapter, Layers, Context, GPS Consent & Accessibility */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-slate-800 bg-slate-900/95 px-4 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-2" role="toolbar" aria-label="Điều khiển chế độ bản đồ 2D và 3D">
          <div className="inline-flex rounded-xl border border-slate-700 bg-slate-800/90 p-0.5">
            <button
              type="button"
              aria-pressed={activeMode === '3d'}
              disabled={reducedMotion}
              onClick={() => setMapMode('3d')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold transition ${
                activeMode === '3d' ? 'bg-emerald-500 text-slate-950' : 'text-slate-300 hover:text-white disabled:opacity-40'
              }`}
            >
              <Box className="h-3.5 w-3.5" /> 3D Bản sao số ({eligibleGlbCount} GLB)
            </button>
            <button
              type="button"
              aria-pressed={activeMode === '2d'}
              onClick={() => setMapMode('2d')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold transition ${
                activeMode === '2d' ? 'bg-emerald-500 text-slate-950' : 'text-slate-300 hover:text-white'
              }`}
            >
              <MapIcon className="h-3.5 w-3.5" /> 2D Nhẹ & Tiếp cận
            </button>
          </div>

          <button
            type="button"
            aria-pressed={showFootprints}
            onClick={() => setShowFootprints((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 ${
              showFootprints ? 'border-emerald-500/60 bg-emerald-950/60 text-emerald-300' : 'border-slate-700 text-slate-400'
            }`}
          >
            <Layers className="h-3.5 w-3.5" /> Khối công trình ({footprints.length})
          </button>

          <button
            type="button"
            aria-pressed={showH3Overlay}
            onClick={() => setShowH3Overlay((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 ${
              showH3Overlay ? 'border-cyan-500/60 bg-cyan-950/60 text-cyan-300' : 'border-slate-700 text-slate-400'
            }`}
          >
            <Hexagon className="h-3.5 w-3.5" /> Lưới H3 công khai
          </button>

          {showH3Overlay && (
            <label className="inline-flex items-center gap-1.5 text-slate-300">
              <span>Độ mờ:</span>
              <input
                type="range"
                aria-label="Độ mờ lưới H3"
                min={0.1}
                max={0.65}
                step={0.05}
                value={h3Opacity}
                onChange={(e) => setH3Opacity(Number(e.target.value))}
                className="w-16 accent-cyan-400"
              />
            </label>
          )}

          <button
            type="button"
            aria-pressed={showContextLayer}
            onClick={() => setShowContextLayer((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 ${
              showContextLayer ? 'border-sky-500/60 bg-sky-950/60 text-sky-300' : 'border-slate-700 text-slate-400'
            }`}
          >
            <CloudRain className="h-3.5 w-3.5" /> Thời tiết & Giao thông
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="search"
            aria-label="Tìm kiếm địa điểm hoặc cổng vào"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            placeholder="Tìm địa điểm, cổng vào…"
            className="rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1.5 text-xs text-white placeholder:text-slate-400 focus:border-emerald-400 focus:outline-none"
          />

          <button
            type="button"
            onClick={() => setGpsAskModal(true)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-slate-200 hover:border-emerald-400"
          >
            <LocateFixed className="h-3.5 w-3.5 text-emerald-400" /> Vị trí của tôi
          </button>

          <button
            type="button"
            aria-pressed={reducedMotion}
            onClick={() => setReducedMotion((v) => !v)}
            className={`rounded-lg border px-2.5 py-1.5 ${
              reducedMotion ? 'border-amber-400 bg-amber-950/60 text-amber-200' : 'border-slate-700 text-slate-400'
            }`}
          >
            Giảm hiệu ứng
          </button>

          {/* Mobile view toggle */}
          <div className="inline-flex rounded-lg border border-slate-700 bg-slate-800 p-0.5 lg:hidden">
            <button
              type="button"
              onClick={() => setMobilePane('map')}
              className={`rounded-md px-2.5 py-1 font-semibold ${mobilePane === 'map' ? 'bg-emerald-500 text-slate-950' : 'text-slate-300'}`}
            >
              Bản đồ
            </button>
            <button
              type="button"
              onClick={() => setMobilePane('timeline')}
              className={`rounded-md px-2.5 py-1 font-semibold ${mobilePane === 'timeline' ? 'bg-emerald-500 text-slate-950' : 'text-slate-300'}`}
            >
              Lịch trình
            </button>
          </div>
        </div>
      </div>

      {/* Weather / Traffic / Flood Context Strip with Honest Timestamp & Stale Status */}
      {showContextLayer && routingContext && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 bg-slate-900/60 px-4 py-1.5 text-[11px] text-slate-300">
          <div className="flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center gap-1 font-semibold text-sky-300">
              <CloudRain className="h-3.5 w-3.5" />
              {sanitizeMapText(routingContext.weather_summary || ' Thời tiết khu vực trung tâm Sài Gòn ổn định')}
            </span>
            {routingContext.flood_risk_level && (
              <span>Mức ngập dự báo: <strong>{sanitizeMapText(routingContext.flood_risk_level)}</strong></span>
            )}
            {gpsNote && <span className="text-emerald-300">{sanitizeMapText(gpsNote)}</span>}
          </div>
          <div className="flex items-center gap-2 text-slate-400">
            <span>Nguồn: {sanitizeMapText(routingContext.source || 'Open-Meteo / Bộ ngữ cảnh định tuyến')}</span>
            {routingContext.observed_at && <span>· Cập nhật: {sanitizeMapText(routingContext.observed_at)}</span>}
            <span
              className={`rounded-full px-2 py-0.5 font-semibold ${
                routingContext.is_stale ? 'bg-amber-500/20 text-amber-300' : 'bg-emerald-500/20 text-emerald-300'
              }`}
            >
              {routingContext.is_stale ? 'Dữ liệu trễ / ước tính' : 'Còn hiệu lực'}
            </span>
          </div>
        </div>
      )}

      {/* GPS Consent Modal */}
      {gpsAskModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Xác nhận quyền truy cập vị trí GPS"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4"
        >
          <div className="max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-5 text-sm shadow-2xl">
            <h2 className="text-base font-bold text-white">Cho phép dùng vị trí hiện tại?</h2>
            <p className="mt-2 text-xs text-slate-300">
              UrbanNexaAI chỉ đọc tọa độ một lần trên trình duyệt của bạn để gợi ý cổng tiếp cận gần nhất, không lưu lịch sử vị trí cá nhân. Bạn hoàn toàn có thể bỏ qua để tiếp tục dùng bản đồ.
            </p>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setGpsAskModal(false)}
                className="rounded-xl border border-slate-700 px-3.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
              >
                Không dùng GPS
              </button>
              <button
                type="button"
                onClick={handleConfirmGps}
                className="rounded-xl bg-emerald-500 px-3.5 py-1.5 text-xs font-bold text-slate-950 hover:bg-emerald-400"
              >
                Đồng ý định vị
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Main Split Workspace: Left/Center 2D or 3D Map + Right/Bottom Synchronized Journey Timeline */}
      <div className="grid flex-1 lg:grid-cols-12">
        {/* MAP VIEWPORT */}
        <div
          className={`relative min-h-[540px] lg:col-span-8 ${
            mobilePane === 'timeline' ? 'hidden lg:block' : 'block'
          }`}
        >
          {activeMode === '3d' ? (
            <div className="relative h-full min-h-[640px] w-full">
              {render3DCanvas()}

              {/* Floating Live Cursor Status Overlay on 3D Canvas */}
              <div className="pointer-events-auto absolute bottom-4 left-4 z-20 max-w-md rounded-2xl border border-slate-700/80 bg-slate-900/90 p-3.5 text-xs shadow-xl backdrop-blur">
                <div className="flex items-center justify-between gap-3">
                  <span className="inline-flex items-center gap-1.5 font-bold text-emerald-400">
                    <Compass className="h-4 w-4" /> Mốc thời gian {formatClock(cursorIso)}
                  </span>
                  {cursorSnap.isEstimatedPosition && (
                    <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-[10px] font-semibold text-amber-300">
                      Vị trí ước tính
                    </span>
                  )}
                </div>
                <p className="mt-1 text-slate-200">{cursorSnap.statusLabelVi}</p>
                <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                  Tọa độ: ({cursorSnap.latitude.toFixed(5)}, {cursorSnap.longitude.toFixed(5)}) · Chế độ 3D giữ nguyên điểm chọn khi chuyển 2D
                </p>
              </div>
            </div>
          ) : (
            <div className="relative h-full min-h-[640px] w-full">
              <MapContainer center={[10.7765, 106.6995]} zoom={15} className="h-full min-h-[640px] w-full z-0">
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />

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
                          color: '#06b6d4',
                          weight: 1.5,
                          fillColor: '#06b6d4',
                          fillOpacity: h3Opacity,
                        }}
                      >
                        <Popup>
                          <div className="text-xs text-slate-800">
                            <p className="font-bold">Ô H3 R{cell.resolution}</p>
                            <p className="font-mono text-[11px]">{sanitizeMapText(cell.h3_cell)}</p>
                            <p>{cell.published_poi_count} điểm tham quan công khai</p>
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
                          color: isSel ? '#10b981' : '#0f766e',
                          weight: isSel ? 3 : 1.8,
                          fillColor: fp.properties.height_estimated ? '#f59e0b' : '#14b8a6',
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
                          <div className="space-y-1 text-xs text-slate-800">
                            <p className="font-bold">{sanitizeMapText(fp.properties.poi_name || 'Khối công trình')}</p>
                            <p>
                              Chiều cao:{' '}
                              <strong>
                                {fp.properties.render_height_m} m{' '}
                                {fp.properties.height_estimated ? '(Ước tính từ số tầng)' : '(Đo đạc thực tế)'}
                              </strong>
                            </p>
                            <p className="text-slate-500">Nguồn: {sanitizeMapText(fp.properties.source_ref)}</p>
                          </div>
                        </Popup>
                      </Polygon>
                    )
                  })}

                {/* Real Backend Route Polylines Colored by Travel Mode */}
                {activePlan.legs.filter(shouldRenderLegLine).map((leg) => {
                  const style = MODE_ROUTE_STYLE[leg.mode] || MODE_ROUTE_STYLE.walking
                  const isDone = cursorSnap.completedLegIds.includes(leg.id)
                  const isActiveLeg = selection.selectedLegId === leg.id || cursorSnap.activeLegId === leg.id
                  const estimated = isLegEstimated(leg)
                  return (
                    <Polyline
                      key={leg.id}
                      positions={leg.coordinates}
                      pathOptions={{
                        color: isDone ? '#64748b' : style.color,
                        weight: isActiveLeg ? 6 : 4,
                        opacity: isDone ? 0.55 : 0.92,
                        dashArray: estimated ? '8 6' : undefined,
                      }}
                      eventHandlers={{
                        click: () => selectLeg(leg.id),
                      }}
                    >
                      <Popup>
                        <div className="text-xs text-slate-800">
                          <p className="font-bold">
                            Chặng {style.labelVi} {estimated ? '· Tuyến ước tính' : '· Lộ trình mạng đường'}
                          </p>
                          <p>
                            Quãng đường: {leg.distance_m ?? '—'} m · Thời gian:{' '}
                            {leg.duration_sec ? Math.round(leg.duration_sec / 60) : '—'} phút
                          </p>
                        </div>
                      </Popup>
                    </Polyline>
                  )
                })}

                {/* Proposed Replan Route Overlay (dashed violet until user confirms!) */}
                {proposedPlan &&
                  proposedPlan.legs.filter(shouldRenderLegLine).map((leg) => (
                    <Polyline
                      key={`prop-${leg.id}`}
                      positions={leg.coordinates}
                      pathOptions={{
                        color: '#a855f7',
                        weight: 4,
                        dashArray: '5 8',
                        opacity: 0.85,
                      }}
                    />
                  ))}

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
                        color: '#ffffff',
                        weight: 2,
                        fillColor: isSelected ? '#10b981' : '#0f766e',
                        fillOpacity: 0.95,
                      }}
                      eventHandlers={{
                        click: () => selectPOI(poi.id, target.entranceId),
                      }}
                    >
                      <Popup>
                        <div className="space-y-1 text-xs text-slate-800">
                          <p className="font-bold">{sanitizeMapText(poi.name)}</p>
                          <p className="text-slate-600">
                            Cổng đích: <strong>{sanitizeMapText(target.label)}</strong>
                          </p>
                          <p className="text-slate-500">
                            Giờ mở cửa: {sanitizeMapText(poi.opening_hours || 'Chưa công bố (Unknown)')}
                          </p>
                          <Link to={`/places/${poi.id}`} className="inline-block font-semibold text-teal-700 underline">
                            Xem trang địa điểm →
                          </Link>
                        </div>
                      </Popup>
                    </CircleMarker>
                  )
                })}

                {/* Live Time-of-Day Traveler Marker */}
                <CircleMarker
                  center={[cursorSnap.latitude, cursorSnap.longitude]}
                  radius={10}
                  pathOptions={{
                    color: '#0f172a',
                    weight: 2.5,
                    fillColor: '#f59e0b',
                    fillOpacity: 1,
                  }}
                >
                  <Popup>
                    <div className="text-xs text-slate-800">
                      <p className="font-bold">Vị trí lúc {formatClock(cursorIso)}</p>
                      <p>{sanitizeMapText(cursorSnap.statusLabelVi)}</p>
                    </div>
                  </Popup>
                </CircleMarker>

                {userGps && (
                  <CircleMarker
                    center={userGps}
                    radius={8}
                    pathOptions={{ color: '#ffffff', weight: 2, fillColor: '#2563eb', fillOpacity: 1 }}
                  />
                )}
              </MapContainer>
            </div>
          )}
        </div>

        {/* SYNCHRONIZED JOURNEY TIMELINE, TOP-5 COMPARISON, GATE PICKER & REPLAN */}
        <aside
          aria-label="Bảng lịch trình đồng bộ theo thời gian và chọn cổng tiếp cận"
          className={`flex max-h-[calc(100vh-150px)] flex-col overflow-y-auto border-l border-slate-800 bg-slate-900/95 p-4 lg:col-span-4 ${
            mobilePane === 'map' ? 'hidden lg:flex' : 'flex'
          }`}
        >
          {/* Selected POI & Gate Selector */}
          {selectedPoiObj && (
            <div className="mb-4 rounded-2xl border border-emerald-500/40 bg-emerald-950/30 p-3.5 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-400">
                    Địa điểm & Cổng tiếp cận đang chọn
                  </span>
                  <h3 className="mt-0.5 text-sm font-bold text-white">{selectedPoiObj.name}</h3>
                  <p className="text-slate-300">{selectedPoiObj.address || 'Trung tâm Sài Gòn'}</p>
                </div>
                <Link
                  to={`/places/${selectedPoiObj.id}`}
                  className="rounded-lg bg-emerald-500/20 px-2.5 py-1 font-semibold text-emerald-300 hover:bg-emerald-500/30"
                >
                  Chi tiết
                </Link>
              </div>
              <div className="mt-2 flex flex-wrap gap-2 text-[11px] text-slate-300">
                <span>Giờ mở: {selectedPoiObj.opening_hours || 'Chưa rõ (Unknown)'}</span>
                {selectedPoiObj.min_price_vnd != null && (
                  <span>· Giá từ: {selectedPoiObj.min_price_vnd.toLocaleString('vi-VN')} đ</span>
                )}
              </div>
              {selectedPoiObj.entrances.length > 0 && (
                <div className="mt-2.5 space-y-1.5">
                  <p className="font-semibold text-slate-200">Chọn đúng cổng vào cho định tuyến:</p>
                  <div className="flex flex-wrap gap-1.5">
                    {selectedPoiObj.entrances.map((ent) => {
                      const activeGate =
                        selection.selectedEntranceId === ent.id ||
                        (!selection.selectedEntranceId && ent.is_primary)
                      return (
                        <button
                          key={ent.id}
                          type="button"
                          onClick={() => selectEntrance(ent.id)}
                          className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-medium ${
                            activeGate
                              ? 'border-emerald-400 bg-emerald-500 text-slate-950 font-bold'
                              : 'border-slate-700 bg-slate-800 text-slate-200 hover:border-slate-500'
                          }`}
                        >
                          <DoorOpen className="h-3 w-3" /> {ent.label}
                        </button>
                      )
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Top-5 Plan Switcher */}
          <div className="mb-4">
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                So sánh Top 5 Phương án Hành trình
              </h2>
              <span className="text-[11px] text-emerald-400">
                {activePlan.estimated_cost_vnd.toLocaleString('vi-VN')} đ
              </span>
            </div>
            <div className="space-y-1.5">
              {TOP_5_DEMO_PLANS.map((plan) => {
                const isSelected = plan.itinerary_id === activePlan.itinerary_id
                return (
                  <button
                    key={plan.itinerary_id}
                    type="button"
                    onClick={() => {
                      setProposedReplanId(null)
                      selectPlan(plan.itinerary_id, plan.version)
                    }}
                    className={`w-full rounded-xl border px-3 py-2 text-left text-xs transition ${
                      isSelected
                        ? 'border-emerald-400 bg-emerald-500/15 text-white'
                        : 'border-slate-800 bg-slate-800/50 text-slate-300 hover:border-slate-700'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">{plan.title}</span>
                      <span className="shrink-0 font-mono text-[11px] text-emerald-300">
                        {(plan.estimated_cost_vnd / 1000).toFixed(0)}k
                      </span>
                    </div>
                  </button>
                )
              })}
            </div>

            {activePlan.itinerary_id !== baselinePlan.itinerary_id && (
              <div className="mt-2 rounded-xl border border-slate-700/80 bg-slate-800/70 px-3 py-2 text-[11px] text-slate-300">
                So với Phương án 1:{' '}
                <strong>
                  {planDiff.costDeltaVnd >= 0 ? '+' : ''}
                  {planDiff.costDeltaVnd.toLocaleString('vi-VN')} đ
                </strong>{' '}
                · Thời gian di chuyển:{' '}
                <strong>
                  {planDiff.travelDeltaMin >= 0 ? '+' : ''}
                  {planDiff.travelDeltaMin} phút
                </strong>{' '}
                · Điểm bắt buộc: <strong>{planDiff.mandatoryPreserved ? 'Đảm bảo đủ' : 'Thay đổi'}</strong>
              </div>
            )}
          </div>

          {/* Time-of-Day Playback Slider */}
          <div className="mb-4 rounded-2xl border border-slate-800 bg-slate-800/60 p-3.5 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 font-bold text-white">
                <CalendarClock className="h-4 w-4 text-amber-400" /> Mô phỏng vị trí theo giờ:{' '}
                <span className="font-mono text-amber-300">{formatClock(cursorIso)}</span>
              </span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  aria-label={isPlaying ? 'Tạm dừng mô phỏng' : 'Phát mô phỏng theo giờ'}
                  onClick={() => setIsPlaying((v) => !v)}
                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-500 px-2.5 py-1 font-bold text-slate-950 hover:bg-emerald-400"
                >
                  {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                  {isPlaying ? 'Dừng' : 'Chạy'}
                </button>
                <button
                  type="button"
                  aria-label="Đặt về 12:00 trưa"
                  onClick={() => {
                    setIsPlaying(false)
                    setSliderMinutes(12 * 60)
                  }}
                  className="rounded-lg border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-700"
                >
                  12:00
                </button>
              </div>
            </div>
            <input
              type="range"
              aria-label="Thanh trượt thời gian trong ngày"
              min={8 * 60}
              max={16 * 60 + 30}
              step={5}
              value={sliderMinutes}
              onChange={(e) => {
                setIsPlaying(false)
                setSliderMinutes(Number(e.target.value))
              }}
              className="mt-2.5 w-full accent-amber-400"
            />
            <p className="mt-1.5 text-[11px] text-slate-300">{cursorSnap.statusLabelVi}</p>
          </div>

          {/* Delay & Replan Proposal Control (never auto-confirms, preserves booked slots!) */}
          <div className="mb-4 rounded-2xl border border-slate-800 bg-slate-800/40 p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-slate-200">Xử lý trễ giờ / Mưa bất chợt</span>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  onClick={() => setProposedReplanId('plan-rain-indoor-04')}
                  className="inline-flex items-center gap-1 rounded-lg border border-violet-500/50 bg-violet-950/60 px-2.5 py-1 text-[11px] font-semibold text-violet-200 hover:bg-violet-900/60"
                >
                  <Sparkles className="h-3 w-3" /> Đề xuất đổi lịch tránh mưa
                </button>
                <button
                  type="button"
                  onClick={() => setStaleSimulated(true)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1 text-[11px] text-slate-400 hover:text-white"
                  title="Kiểm tra luồng thông báo khi Admin vừa sửa cổng vào"
                >
                  <RotateCcw className="h-3 w-3" /> Thử cờ Stale
                </button>
              </div>
            </div>

            {proposedPlan && replanDiff && (
              <div className="mt-3 space-y-2 rounded-xl border border-violet-500/40 bg-violet-950/30 p-3 text-[11px]">
                <p className="font-bold text-violet-200">Đề xuất: {proposedPlan.title}</p>
                <p className="text-emerald-300">
                  <CheckCircle2 className="mr-1 inline h-3.5 w-3.5" />
                  Bảo toàn ca đã đặt chỗ: {replanDiff.allBookedPreserved ? 'Giữ nguyên 100% booking đã xác nhận' : 'Cần kiểm tra'}
                </p>
                <p className="text-slate-300">
                  Chặng đã đi qua: {replanDiff.completedStopIds.length} điểm · Bỏ điểm tùy chọn ngoài trời:{' '}
                  {replanDiff.droppedOptionalStops.map((s) => s.name).join(', ') || 'Không'}
                </p>
                <div className="flex justify-end gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => setProposedReplanId(null)}
                    className="rounded-lg border border-slate-700 px-2.5 py-1 text-slate-300"
                  >
                    Giữ lịch hiện tại
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      selectPlan(proposedPlan.itinerary_id, proposedPlan.version)
                      setProposedReplanId(null)
                    }}
                    className="rounded-lg bg-violet-500 px-2.5 py-1 font-bold text-white hover:bg-violet-400"
                  >
                    Xác nhận áp dụng
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Detailed Stop & Leg Timeline */}
          <div className="space-y-2.5">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">
              Dòng thời gian Điểm dừng & Cổng tiếp cận
            </h3>
            {activePlan.stops.map((stop, idx) => {
              const isCurrent = cursorSnap.activeStopId === stop.id
              const isDone = cursorSnap.completedStopIds.includes(stop.id)
              const nextLeg = activePlan.legs[idx]
              return (
                <div key={stop.id} className="space-y-2">
                  <button
                    type="button"
                    onClick={() => selectPOI(stop.poi_id, stop.entrance_id)}
                    className={`w-full rounded-xl border p-3 text-left text-xs transition ${
                      isCurrent
                        ? 'border-amber-400 bg-amber-500/15'
                        : isDone
                          ? 'border-slate-800 bg-slate-900/50 opacity-65'
                          : 'border-slate-800 bg-slate-800/60 hover:border-slate-700'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] text-emerald-300">
                        {formatClock(stop.arrival_at)} – {formatClock(stop.departure_at)}
                      </span>
                      <div className="flex items-center gap-1">
                        {stop.is_mandatory && (
                          <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300">
                            Bắt buộc
                          </span>
                        )}
                        {stop.has_confirmed_booking && (
                          <span className="rounded bg-sky-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-sky-300">
                            Ca cố định đã đặt
                          </span>
                        )}
                      </div>
                    </div>
                    <p className="mt-1 font-bold text-white">{stop.name}</p>
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      Cổng vào: {stop.entrance_label || 'Cổng chính'} · Chi phí:{' '}
                      {stop.cost_vnd.toLocaleString('vi-VN')} đ
                      {stop.wait_duration_min > 0 ? ` · Đệm chờ ca: ${stop.wait_duration_min} phút` : ''}
                    </p>
                  </button>

                  {nextLeg && (
                    <button
                      type="button"
                      onClick={() => selectLeg(nextLeg.id)}
                      className={`flex w-full items-center justify-between rounded-lg border px-3 py-1.5 text-[11px] ${
                        selection.selectedLegId === nextLeg.id || cursorSnap.activeLegId === nextLeg.id
                          ? 'border-cyan-400 bg-cyan-950/50 text-cyan-200'
                          : 'border-slate-800/90 bg-slate-900/80 text-slate-400'
                      }`}
                    >
                      <span className="inline-flex items-center gap-1.5">
                        <Route className="h-3.5 w-3.5" />
                        {MODE_ROUTE_STYLE[nextLeg.mode]?.labelVi ?? nextLeg.mode} · {nextLeg.distance_m ?? 0} m (
                        {nextLeg.duration_sec ? Math.round(nextLeg.duration_sec / 60) : 0} phút)
                      </span>
                      {isLegEstimated(nextLeg) && (
                        <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">
                          Ước tính
                        </span>
                      )}
                    </button>
                  )}
                </div>
              )
            })}
            <p className="pt-1 text-[11px] text-slate-400">
              Hạn kết thúc hành trình: <strong>{formatClock(activePlan.return_deadline)}</strong>
            </p>
          </div>
        </aside>
      </div>
    </div>
  )
}
