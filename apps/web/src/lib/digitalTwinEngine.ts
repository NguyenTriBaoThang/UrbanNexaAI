/**
 * Pure deterministic engine for Interactive 2D/3D Digital Twin:
 * - XSS & GLB URI allowlist guards
 * - Viewport + zoom + versioned GLB concurrency scheduler (maxConcurrent = 2)
 * - Entrance-first routing target resolution
 * - Time-of-day journey cursor interpolation along real backend polylines
 * - Top-5 plan comparison & delay/replan diff preserving confirmed bookings
 */

export type TravelModeKey = 'walking' | 'motorbike' | 'motorcycle' | 'car' | 'driving' | 'transit'

export interface TwinEntrance {
  id: string
  poi_id: string
  label: string
  access_type: 'main' | 'pedestrian' | 'dropoff' | 'wheelchair' | 'ticket_gate'
  latitude: number
  longitude: number
  allowed_modes?: string[]
  is_primary: boolean
  active: boolean
}

export interface TwinPOI {
  id: string
  name: string
  category: string
  latitude: number
  longitude: number
  address: string
  ward_code?: string | null
  h3_r9?: string | null
  opening_hours?: string | null
  open_state?: 'open' | 'closed' | 'temporarily_closed' | 'unknown'
  visit_mode?: 'FREE_VISIT' | 'BOOKED_SLOT' | 'HYBRID'
  min_price_vnd?: number | null
  source_url?: string | null
  source_attribution?: string | null
  data_version?: string
  entrances: TwinEntrance[]
}

export interface TwinAsset {
  glb_id: string
  display_name: string
  poi_id: string | null
  footprint_id: string | null
  uri: string
  versioned_uri: string
  anchor_lat: number
  anchor_lon: number
  altitude_m: number
  heading_deg: number
  pitch_deg: number
  roll_deg: number
  scale_m: number
  lod_min_zoom: number
  lod_mode: 'glb' | 'extrusion'
  version: number
  file_size_bytes: number | null
  glb_valid: boolean
  license: string
  source_name: string
  review_status: 'approved' | 'draft' | 'missing' | 'invalid' | 'archived'
  fallback_to_extrusion: boolean
}

export interface JourneyStopItem {
  id: string
  poi_id: string
  name: string
  stop_type: 'experience_slot' | 'poi_visit' | 'transit_waypoint'
  entrance_id: string | null
  entrance_label?: string | null
  latitude: number
  longitude: number
  arrival_at: string
  start_at: string
  departure_at: string
  wait_duration_min: number
  cost_vnd: number
  is_mandatory?: boolean
  has_confirmed_booking?: boolean
}

export interface JourneyLegItem {
  id: string
  from_stop_id: string
  to_stop_id: string
  from_entrance_id?: string | null
  to_entrance_id?: string | null
  mode: TravelModeKey
  departure_at: string
  duration_sec: number | null
  distance_m: number | null
  status: 'ok' | 'fallback_haversine' | 'estimated' | 'unavailable'
  coordinates: [number, number][] // [lat, lon] pairs from real backend geometry
  network_version?: string
}

export interface SynchronizedJourneyPlan {
  itinerary_id: string
  title: string
  version: number
  catalog_version: string
  network_version: string
  estimated_cost_vnd: number
  return_deadline: string
  catalog_stale?: boolean
  routing_stale?: boolean
  stops: JourneyStopItem[]
  legs: JourneyLegItem[]
}

export interface JourneyCursorSnapshot {
  cursorTimeIso: string
  phase: 'before_trip' | 'waiting' | 'visiting' | 'transiting' | 'completed'
  latitude: number
  longitude: number
  bearingDeg: number
  activeStopId: string | null
  activeLegId: string | null
  completedStopIds: string[]
  completedLegIds: string[]
  isEstimatedPosition: boolean
  statusLabelVi: string
}

const ALLOWED_GLB_PATH_RE = /^\/models_3d\/[A-Za-z0-9_./-]+\.glb(?:\?v=\d+)?$/

export function sanitizeMapText(raw: string | null | undefined): string {
  if (!raw) return ''
  return String(raw)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}

export function isAllowedGlbAssetUri(uri: string | null | undefined): boolean {
  if (!uri) return false
  const trimmed = uri.trim()
  if (
    trimmed.includes('..') ||
    trimmed.includes('//') ||
    trimmed.includes('\\') ||
    trimmed.includes(':') ||
    trimmed.includes('<') ||
    trimmed.includes('>')
  ) {
    return false
  }
  return ALLOWED_GLB_PATH_RE.test(trimmed)
}

export function shouldStreamGlbAsset(
  asset: TwinAsset,
  viewport: { minLat: number; minLon: number; maxLat: number; maxLon: number; zoom: number },
  options: { mapMode: '2d' | '3d'; reducedMotion?: boolean },
): boolean {
  if (options.mapMode === '2d' || options.reducedMotion) return false
  if (asset.review_status !== 'approved' || !asset.glb_valid || asset.fallback_to_extrusion) return false
  if (!isAllowedGlbAssetUri(asset.versioned_uri || asset.uri)) return false
  if (viewport.zoom < asset.lod_min_zoom) return false
  const pad = 0.0035
  return (
    asset.anchor_lat >= viewport.minLat - pad &&
    asset.anchor_lat <= viewport.maxLat + pad &&
    asset.anchor_lon >= viewport.minLon - pad &&
    asset.anchor_lon <= viewport.maxLon + pad
  )
}

export class GlbStreamScheduler<T> {
  private readonly maxConcurrent: number
  private activeCount = 0
  private readonly cache = new Map<string, T>()
  private readonly latestVersionByGlb = new Map<string, number>()
  private readonly queue: Array<() => void> = []

  constructor(maxConcurrent = 2) {
    this.maxConcurrent = Math.max(1, maxConcurrent)
  }

  cacheKey(glbId: string, version: number): string {
    return `${glbId}@v${version}`
  }

  getActiveCount(): number {
    return this.activeCount
  }

  hasCached(glbId: string, version: number): boolean {
    return this.cache.has(this.cacheKey(glbId, version))
  }

  invalidateStaleVersions(glbId: string, currentVersion: number): number {
    const prev = this.latestVersionByGlb.get(glbId)
    this.latestVersionByGlb.set(glbId, currentVersion)
    let evicted = 0
    if (prev !== undefined && prev !== currentVersion) {
      for (const key of [...this.cache.keys()]) {
        if (key.startsWith(`${glbId}@v`) && key !== this.cacheKey(glbId, currentVersion)) {
          this.cache.delete(key)
          evicted += 1
        }
      }
    }
    return evicted
  }

  async load(glbId: string, version: number, loader: () => Promise<T>): Promise<T> {
    this.invalidateStaleVersions(glbId, version)
    const key = this.cacheKey(glbId, version)
    const cached = this.cache.get(key)
    if (cached !== undefined) return cached

    if (this.activeCount >= this.maxConcurrent) {
      await new Promise<void>((resolve) => this.queue.push(resolve))
    }
    const afterWait = this.cache.get(key)
    if (afterWait !== undefined) return afterWait

    this.activeCount += 1
    try {
      const result = await loader()
      this.cache.set(key, result)
      return result
    } finally {
      this.activeCount -= 1
      const next = this.queue.shift()
      if (next) next()
    }
  }
}

export function resolvePoiTargetEntrance(
  poi: TwinPOI,
  preferredEntranceId?: string | null,
): { entranceId: string | null; latitude: number; longitude: number; label: string } {
  const activeEnts = (poi.entrances || []).filter((e) => e.active)
  if (preferredEntranceId) {
    const exact = activeEnts.find((e) => e.id === preferredEntranceId)
    if (exact) {
      return {
        entranceId: exact.id,
        latitude: exact.latitude,
        longitude: exact.longitude,
        label: exact.label,
      }
    }
  }
  const primary = activeEnts.find((e) => e.is_primary) ?? activeEnts[0]
  if (primary) {
    return {
      entranceId: primary.id,
      latitude: primary.latitude,
      longitude: primary.longitude,
      label: primary.label,
    }
  }
  return {
    entranceId: null,
    latitude: poi.latitude,
    longitude: poi.longitude,
    label: poi.name,
  }
}

export const MODE_ROUTE_STYLE: Record<TravelModeKey, { color: string; labelVi: string }> = {
  walking: { color: '#059669', labelVi: 'Đi bộ' },
  motorbike: { color: '#d97706', labelVi: 'Xe máy' },
  motorcycle: { color: '#d97706', labelVi: 'Xe máy' },
  car: { color: '#0284c7', labelVi: 'Ô tô' },
  driving: { color: '#0284c7', labelVi: 'Ô tô' },
  transit: { color: '#7c3aed', labelVi: 'Phương tiện công cộng' },
}

export function shouldRenderLegLine(leg: JourneyLegItem): boolean {
  // Never draw a fake straight line when routing is unavailable
  return leg.status !== 'unavailable' && Array.isArray(leg.coordinates) && leg.coordinates.length >= 2
}

export function isLegEstimated(leg: JourneyLegItem): boolean {
  return leg.status === 'fallback_haversine' || leg.status === 'estimated'
}

function haversineMeters(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180
  const dLat = toRad(lat2 - lat1)
  const dLon = toRad(lon2 - lon1)
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2
  return 2 * 6_371_008.8 * Math.asin(Math.min(1, Math.sqrt(a)))
}

function bearingDegrees(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const toRad = (d: number) => (d * Math.PI) / 180
  const y = Math.sin(toRad(lon2 - lon1)) * Math.cos(toRad(lat2))
  const x =
    Math.cos(toRad(lat1)) * Math.sin(toRad(lat2)) -
    Math.sin(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.cos(toRad(lon2 - lon1))
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360
}

function interpolatePolyline(
  coords: [number, number][],
  progress01: number,
): { latitude: number; longitude: number; bearingDeg: number } {
  if (coords.length === 0) return { latitude: 10.7769, longitude: 106.7009, bearingDeg: 0 }
  if (coords.length === 1 || progress01 <= 0) {
    const b = coords.length > 1 ? bearingDegrees(coords[0][0], coords[0][1], coords[1][0], coords[1][1]) : 0
    return { latitude: coords[0][0], longitude: coords[0][1], bearingDeg: Math.round(b) }
  }
  if (progress01 >= 1) {
    const last = coords[coords.length - 1]
    const prev = coords[coords.length - 2]
    return {
      latitude: last[0],
      longitude: last[1],
      bearingDeg: Math.round(bearingDegrees(prev[0], prev[1], last[0], last[1])),
    }
  }

  const segLengths: number[] = []
  let total = 0
  for (let i = 0; i < coords.length - 1; i += 1) {
    const d = haversineMeters(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
    segLengths.push(d)
    total += d
  }
  if (total <= 0.01) {
    return { latitude: coords[0][0], longitude: coords[0][1], bearingDeg: 0 }
  }

  const targetDist = progress01 * total
  let acc = 0
  for (let i = 0; i < segLengths.length; i += 1) {
    const seg = segLengths[i]
    if (acc + seg >= targetDist) {
      const t = seg > 0 ? (targetDist - acc) / seg : 0
      const [lat1, lon1] = coords[i]
      const [lat2, lon2] = coords[i + 1]
      return {
        latitude: Number((lat1 + t * (lat2 - lat1)).toFixed(6)),
        longitude: Number((lon1 + t * (lon2 - lon1)).toFixed(6)),
        bearingDeg: Math.round(bearingDegrees(lat1, lon1, lat2, lon2)),
      }
    }
    acc += seg
  }
  const end = coords[coords.length - 1]
  return { latitude: end[0], longitude: end[1], bearingDeg: 0 }
}

export function evaluateJourneyCursor(
  plan: SynchronizedJourneyPlan,
  cursorTimeIso: string,
): JourneyCursorSnapshot {
  const tMs = Date.parse(cursorTimeIso)
  const stops = plan.stops
  if (!stops.length || Number.isNaN(tMs)) {
    return {
      cursorTimeIso,
      phase: 'before_trip',
      latitude: 10.7769,
      longitude: 106.7009,
      bearingDeg: 0,
      activeStopId: null,
      activeLegId: null,
      completedStopIds: [],
      completedLegIds: [],
      isEstimatedPosition: false,
      statusLabelVi: 'Chưa bắt đầu hành trình',
    }
  }

  const completedStopIds: string[] = []
  const completedLegIds: string[] = []

  const firstArrivalMs = Date.parse(stops[0].arrival_at)
  if (tMs < firstArrivalMs) {
    return {
      cursorTimeIso,
      phase: 'before_trip',
      latitude: stops[0].latitude,
      longitude: stops[0].longitude,
      bearingDeg: 0,
      activeStopId: stops[0].id,
      activeLegId: null,
      completedStopIds: [],
      completedLegIds: [],
      isEstimatedPosition: false,
      statusLabelVi: `Chuẩn bị khởi hành tới ${stops[0].name}`,
    }
  }

  // 1. Check if cursor sits inside a stop window (waiting/lunch break or active visit -> pause at POI gate!)
  for (const stop of stops) {
    const arrMs = Date.parse(stop.arrival_at)
    const startMs = Date.parse(stop.start_at || stop.arrival_at)
    const depMs = Date.parse(stop.departure_at)
    if (depMs < tMs) {
      completedStopIds.push(stop.id)
      continue
    }
    if (tMs >= arrMs && tMs <= depMs) {
      const isWaiting = tMs < startMs
      for (const leg of plan.legs) {
        const legEnd = Date.parse(leg.departure_at) + (leg.duration_sec ?? 0) * 1000
        if (legEnd <= arrMs + 1000) completedLegIds.push(leg.id)
      }
      return {
        cursorTimeIso,
        phase: isWaiting ? 'waiting' : 'visiting',
        latitude: stop.latitude,
        longitude: stop.longitude,
        bearingDeg: 0,
        activeStopId: stop.id,
        activeLegId: null,
        completedStopIds,
        completedLegIds,
        isEstimatedPosition: false,
        statusLabelVi: isWaiting
          ? `Đang nghỉ/chờ mở ca tại ${stop.name}`
          : `Đang trải nghiệm tại ${stop.name}`,
      }
    }
  }

  // 2. Check if cursor sits along a transit leg between stops
  for (const leg of plan.legs) {
    const legStartMs = Date.parse(leg.departure_at)
    const durMs = Math.max(60_000, (leg.duration_sec ?? 600) * 1000)
    const legEndMs = legStartMs + durMs
    if (legEndMs < tMs) {
      if (!completedLegIds.includes(leg.id)) completedLegIds.push(leg.id)
      continue
    }
    if (tMs >= legStartMs && tMs <= legEndMs) {
      const ratio = (tMs - legStartMs) / durMs
      const interp = interpolatePolyline(leg.coordinates, ratio)
      const est = isLegEstimated(leg) || leg.status === 'unavailable'
      const toStop = stops.find((s) => s.id === leg.to_stop_id)
      return {
        cursorTimeIso,
        phase: 'transiting',
        latitude: interp.latitude,
        longitude: interp.longitude,
        bearingDeg: interp.bearingDeg,
        activeStopId: null,
        activeLegId: leg.id,
        completedStopIds,
        completedLegIds,
        isEstimatedPosition: est,
        statusLabelVi: `Đang di chuyển tới ${toStop?.name ?? 'điểm tiếp theo'}${est ? ' (tuyến ước tính)' : ''}`,
      }
    }
  }

  const last = stops[stops.length - 1]
  return {
    cursorTimeIso,
    phase: 'completed',
    latitude: last.latitude,
    longitude: last.longitude,
    bearingDeg: 0,
    activeStopId: last.id,
    activeLegId: null,
    completedStopIds: stops.map((s) => s.id),
    completedLegIds: plan.legs.map((l) => l.id),
    isEstimatedPosition: false,
    statusLabelVi: 'Đã hoàn thành hành trình trong ngày',
  }
}

export function comparePlanAgainstBaseline(
  baseline: SynchronizedJourneyPlan,
  candidate: SynchronizedJourneyPlan,
) {
  const basePois = new Set(baseline.stops.map((s) => s.poi_id))
  const candPois = new Set(candidate.stops.map((s) => s.poi_id))
  const addedPoiIds = [...candPois].filter((id) => !basePois.has(id))
  const removedPoiIds = [...basePois].filter((id) => !candPois.has(id))
  const baseTravelSec = baseline.legs.reduce((acc, l) => acc + (l.duration_sec ?? 0), 0)
  const candTravelSec = candidate.legs.reduce((acc, l) => acc + (l.duration_sec ?? 0), 0)
  return {
    costDeltaVnd: candidate.estimated_cost_vnd - baseline.estimated_cost_vnd,
    travelDeltaMin: Math.round((candTravelSec - baseTravelSec) / 60),
    addedPoiIds,
    removedPoiIds,
    mandatoryPreserved: baseline.stops
      .filter((s) => s.is_mandatory)
      .every((s) => candPois.has(s.poi_id)),
  }
}

export function computeReplanProposalDiff(
  currentPlan: SynchronizedJourneyPlan,
  proposedPlan: SynchronizedJourneyPlan,
  cursorTimeIso: string,
) {
  const snap = evaluateJourneyCursor(currentPlan, cursorTimeIso)
  const lockedBookedStops = currentPlan.stops.filter((s) => s.has_confirmed_booking)
  const propPoiIds = new Set(proposedPlan.stops.map((s) => s.poi_id))
  const allBookedPreserved = lockedBookedStops.every((s) => propPoiIds.has(s.poi_id))
  const currentPois = new Set(currentPlan.stops.map((s) => s.poi_id))

  return {
    completedStopIds: snap.completedStopIds,
    completedLegIds: snap.completedLegIds,
    currentPosition: [snap.latitude, snap.longitude] as [number, number],
    lockedBookedStopIds: lockedBookedStops.map((s) => s.id),
    allBookedPreserved,
    addedStops: proposedPlan.stops.filter((s) => !currentPois.has(s.poi_id)),
    droppedOptionalStops: currentPlan.stops.filter(
      (s) => !propPoiIds.has(s.poi_id) && !s.has_confirmed_booking,
    ),
    costDeltaVnd: proposedPlan.estimated_cost_vnd - currentPlan.estimated_cost_vnd,
    requiresUserConfirmation: true,
  }
}
