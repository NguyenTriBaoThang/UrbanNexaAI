import type {
  EntranceSummary,
  GeoVizCalibration,
  ItineraryLegContract,
  MatrixResult,
  Routing,
  PlanPreviewContract,
  POISummary,
  StructuredTripRequest,
} from './contracts'

/**
 * Sample Pilot Scenario (Page 7 reference) covering the 4 core Central HCMC wards:
 * Tan Dinh, Sai Gon, Ben Thanh, Cau Ong Lanh. Allows M1-M5 modules to run standalone
 * without live upstream providers or database connectivity.
 */
export const MOCK_PAGE7_POIS: (POISummary & { ward: string; address: string })[] = [
  {
    id: 'poi-buu-dien-trung-tam',
    name: 'Bưu điện Trung tâm Sài Gòn',
    ward: 'Sài Gòn',
    district: 'Quận 1',
    address: '2 Công xã Paris, Phường Sài Gòn, TP.HCM',
    latitude: 10.7798,
    longitude: 106.6999,
    h3_r9: '8965b566a3fffff',
    category: 'heritage',
    verification_status: 'verified',
    data_revision: 1,
  },
  {
    id: 'poi-dinh-doc-lap',
    name: 'Dinh Độc Lập',
    ward: 'Bến Thành',
    district: 'Quận 1',
    address: '135 Nam Kỳ Khởi Nghĩa, Phường Bến Thành, TP.HCM',
    latitude: 10.777,
    longitude: 106.6953,
    h3_r9: '8965b56632bffff',
    category: 'heritage',
    verification_status: 'verified',
    data_revision: 1,
  },
  {
    id: 'poi-ben-thanh-market',
    name: 'Chợ Bến Thành',
    ward: 'Bến Thành',
    district: 'Quận 1',
    address: 'Đường Lê Lợi, Phường Bến Thành, TP.HCM',
    latitude: 10.7721,
    longitude: 106.6983,
    h3_r9: '8965b566323ffff',
    category: 'food',
    verification_status: 'verified',
    data_revision: 1,
  },
  {
    id: 'poi-tan-dinh-church',
    name: 'Nhà thờ Tân Định',
    ward: 'Tân Định',
    district: 'Quận 1',
    address: '289 Hai Bà Trưng, Phường Tân Định, TP.HCM',
    latitude: 10.7891,
    longitude: 106.6908,
    h3_r9: '8965b566253ffff',
    category: 'heritage',
    verification_status: 'verified',
    data_revision: 1,
  },
  {
    id: 'poi-bao-tang-my-thuat',
    name: 'Bảo tàng Mỹ thuật TP.HCM',
    ward: 'Cầu Ông Lãnh',
    district: 'Quận 1',
    address: '97A Phó Đức Chính, Phường Cầu Ông Lãnh, TP.HCM',
    latitude: 10.7699,
    longitude: 106.6992,
    h3_r9: '8965b566347ffff',
    category: 'culture',
    verification_status: 'verified',
    data_revision: 1,
  },
]

export const MOCK_PAGE7_ENTRANCES: EntranceSummary[] = [
  {
    entrance_id: 'ent-buu-dien-main-gate',
    poi_id: 'poi-buu-dien-trung-tam',
    label: 'Cổng chính Công xã Paris',
    access_type: 'main',
    latitude: 10.7798,
    longitude: 106.6999,
    is_primary: true,
  },
  {
    entrance_id: 'ent-dinh-main-gate',
    poi_id: 'poi-dinh-doc-lap',
    label: 'Cổng chính Nam Kỳ Khởi Nghĩa',
    access_type: 'ticket_gate',
    latitude: 10.777,
    longitude: 106.6956,
    is_primary: true,
  },
  {
    entrance_id: 'ent-ben-thanh-south',
    poi_id: 'poi-ben-thanh-market',
    label: 'Cửa Nam Chợ Bến Thành',
    access_type: 'pedestrian',
    latitude: 10.7717,
    longitude: 106.6981,
    is_primary: true,
  },
  {
    entrance_id: 'ent-tan-dinh-main',
    poi_id: 'poi-tan-dinh-church',
    label: 'Cổng chính Hai Bà Trưng',
    access_type: 'main',
    latitude: 10.789,
    longitude: 106.6906,
    is_primary: true,
  },
  {
    entrance_id: 'ent-my-thuat-main',
    poi_id: 'poi-bao-tang-my-thuat',
    label: 'Cổng Phó Đức Chính',
    access_type: 'wheelchair',
    latitude: 10.7698,
    longitude: 106.6993,
    is_primary: true,
  },
]

export const MOCK_PAGE7_MATRIX: MatrixResult = {
  network_version: 'hcmc-pilot-2026.12',
  travel_mode: 'walking',
  departure_at: '2026-12-15T09:00:00+07:00',
  cells: [
    {
      origin_id: 'poi-buu-dien-trung-tam',
      destination_id: 'poi-dinh-doc-lap',
      distance_m: 620,
      duration_s: 480,
      status: 'ok',
    },
    {
      origin_id: 'poi-dinh-doc-lap',
      destination_id: 'poi-ben-thanh-market',
      distance_m: 810,
      duration_s: 610,
      status: 'ok',
    },
    {
      origin_id: 'poi-buu-dien-trung-tam',
      destination_id: 'poi-unreachable-test',
      distance_m: null,
      duration_s: null,
      status: 'unavailable',
    },
  ],
}

export const MOCK_PAGE7_LEGS: ItineraryLegContract[] = [
  {
    id: 'leg-1-buu-dien-to-dinh',
    from_stop_id: 'stop-1-buu-dien',
    to_stop_id: 'stop-2-dinh-doc-lap',
    travel_mode: 'walking',
    departure_at: '2026-12-15T10:30:00+07:00',
    distance_m: 620,
    duration_s: 480,
    status: 'ok',
    polyline: 'u_naAgkijSxHzB',
    network_version: 'hcmc-pilot-2026.12',
  },
]

export const MOCK_PAGE7_PLAN: PlanPreviewContract & {
  legs: ItineraryLegContract[]
  stops: Array<{
    stop_id: string
    order: number
    poi_id: string
    entrance_id: string
    stop_type: 'experience_slot' | 'poi_visit'
    slot_id: string | null
    arrival_at: string
    departure_at: string
  }>
} = {
  itinerary_id: 'itin-mock-001',
  version: 1,
  feasibility_status: 'feasible',
  feasibility_reasons: ['OPENING_HOURS_VERIFIED', 'SLOT_CAPACITY_SUFFICIENT', 'BUDGET_WITHIN_LIMIT'],
  estimated_cost_vnd: 650000,
  total_distance_m: 2450,
  total_travel_s: 960,
  stops: [
    {
      stop_id: 'stop-1-buu-dien',
      order: 1,
      poi_id: 'poi-buu-dien-trung-tam',
      entrance_id: 'ent-buu-dien-main-gate',
      stop_type: 'experience_slot',
      slot_id: 'slot-20261215-0900',
      arrival_at: '2026-12-15T09:00:00+07:00',
      departure_at: '2026-12-15T10:30:00+07:00',
    },
    {
      stop_id: 'stop-2-dinh-doc-lap',
      order: 2,
      poi_id: 'poi-dinh-doc-lap',
      entrance_id: 'ent-dinh-main-gate',
      stop_type: 'poi_visit',
      slot_id: null,
      arrival_at: '2026-12-15T10:38:00+07:00',
      departure_at: '2026-12-15T12:00:00+07:00',
    },
  ],
  legs: MOCK_PAGE7_LEGS,
}

export const MOCK_PAGE7_CHAT_REQUEST: StructuredTripRequest = {
  trip_id: 101,
  session_revision: 2,
  destination: 'tp-hcm-pilot',
  start_at: '2026-12-15T09:00:00+07:00',
  end_at: '2026-12-15T16:00:00+07:00',
  group_size: 2,
  budget_vnd: 1000000,
  travel_mode: 'walking',
  interests: ['heritage', 'coffee', 'craft'],
}

export const MOCK_PAGE7_CHAT_REPLY = {
  conversation_id: 'conv-pilot-001',
  session_revision: 2,
  assistant_mode: 'mock_offline',
  message_vi:
    'Mình gợi ý lộ trình 2 điểm buổi sáng tại khu Sài Gòn – Bến Thành: 09:00 Bưu điện Trung tâm (slot có sẵn), đi bộ 620 m (8 phút) sang Dinh Độc Lập lúc 10:38.',
  message_en:
    'Morning route in Sai Gon & Ben Thanh wards: 09:00 Central Post Office (open slot), followed by a 620 m (8 min) walk to Independence Palace at 10:38.',
  structured_request: MOCK_PAGE7_CHAT_REQUEST,
  plan_preview: MOCK_PAGE7_PLAN,
}

export const MOCK_PAGE7_CALIBRATIONS: GeoVizCalibration[] = [
  {
    model_name: 'nhathoducba',
    display_name: 'Nhà thờ Đức Bà Sài Gòn',
    file_url: '/models_3d/NhaThoDucBa2_cathedral_textured_1004080927_texture.glb',
    latitude: 10.77974,
    longitude: 106.6990404,
    altitude: 0,
    heading: 312.5,
    scale: 77.5,
    poi_id: 'poi-buu-dien-trung-tam',
  },
]

/**
 * Drop-in mock `fetch` implementation so M1-M5 frontend modules run completely
 * standalone via `createApiClient({ fetchImpl: createMockFetch() })`.
 */
export function createMockFetch(): typeof fetch {
  const idempotencyStore = new Map<string, { status: number; body: unknown }>()

  return async (input, init) => {
    const rawUrl = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url
    const url = new URL(rawUrl, 'http://mock.urbannexa.local')
    const path = url.pathname.replace(/^\/api/, '') || '/'
    const method = (init?.method ?? 'GET').toUpperCase()
    const headersObj = init?.headers && !Array.isArray(init.headers) ? (init.headers as Record<string, string>) : {}
    const requestId = headersObj['X-Request-ID'] ?? 'mock-req-id'
    const traceId = headersObj['X-Trace-ID'] ?? requestId
    const idempKey = headersObj['Idempotency-Key']

    const json = (status: number, body: unknown) =>
      new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': 'application/json', 'X-Request-ID': requestId, 'X-Trace-ID': traceId },
      })

    if (method === 'POST' && idempKey) {
      const cached = idempotencyStore.get(`${method}:${path}:${idempKey}`)
      if (cached) return json(cached.status, cached.body)
    }

    if (method === 'GET' && url.pathname === '/health') return json(200, { status: 'ok' })
    if (method === 'GET' && url.pathname === '/ready') {
      return json(200, { status: 'ready', database: 'mock', redis: 'mock', timezone: 'Asia/Ho_Chi_Minh' })
    }
    if (method === 'GET' && path === '/pois') {
      const district = url.searchParams.get('district')?.toLowerCase()
      const items = district
        ? MOCK_PAGE7_POIS.filter((p) => (p.district ?? '').toLowerCase().includes(district) || p.ward.toLowerCase().includes(district))
        : MOCK_PAGE7_POIS
      return json(200, items)
    }
    if (method === 'GET' && path.startsWith('/pois/') && path.endsWith('/entrances')) {
      const poiId = decodeURIComponent(path.split('/')[2] ?? '')
      return json(200, MOCK_PAGE7_ENTRANCES.filter((e) => e.poi_id === poiId))
    }
    if (method === 'GET' && path.startsWith('/pois/')) {
      const poiId = decodeURIComponent(path.split('/')[2] ?? '')
      const found = MOCK_PAGE7_POIS.find((p) => p.id === poiId)
      return found ? json(200, found) : json(404, { error: { code: 'HTTP_ERROR', message: 'POI not found', details: [], request_id: requestId } })
    }
    if (method === 'GET' && path === '/routing/capabilities') {
      return json(200, { provider: 'mock', configured: true, supported_modes: ['walking', 'motorcycle', 'car'] })
    }
    if (method === 'POST' && path === '/routing/route') {
      const request = JSON.parse(String(init?.body ?? '{}')) as Routing.RouteRequest
      return json(200, {
        ...request, source: 'mock', network_version: null, status: 'unavailable',
        reason_code: 'MOCK_NO_ROAD', geometry: null, distance_m: null, duration_sec: null,
        duration_precision: null, departure_applied: false, is_realtime: false,
      } satisfies Routing.RouteResult)
    }
    if (method === 'POST' && path === '/routing/matrix') {
      const request = JSON.parse(String(init?.body ?? '{}'))
      if (!request.mode) return json(200, MOCK_PAGE7_MATRIX)
      const { origins, destinations, mode, departure_at, network_version }: Routing.MatrixRequest = request
      if (!origins?.length || !destinations?.length) return json(422, { detail: 'Provide origins and destinations' })
      // Only the first walking leg is shared by the M0 Python and TypeScript samples.
      const known = MOCK_PAGE7_MATRIX.cells[0]
      const matches = mode === MOCK_PAGE7_MATRIX.travel_mode && departure_at === MOCK_PAGE7_MATRIX.departure_at
        && (network_version == null || network_version === MOCK_PAGE7_MATRIX.network_version)
      const cells = origins.flatMap(origin => destinations.map((destination): Routing.MatrixCell => {
        const pair = { origin_id: origin.id, destination_id: destination.id }
        if (matches && origin.id === known.origin_id && destination.id === known.destination_id
          && known.distance_m != null && known.duration_s != null) {
          return { ...pair, status: 'ok', distance_m: known.distance_m, duration_sec: known.duration_s }
        }
        return { ...pair, status: 'unavailable', distance_m: null, duration_sec: null }
      }))
      return json(200, {
        mode, departure_at, network_version: matches ? MOCK_PAGE7_MATRIX.network_version : null, cells,
      } satisfies Routing.MatrixResult)
    }
    if (method === 'GET' && path === '/models-3d/calibration') {
      return json(200, { models: MOCK_PAGE7_CALIBRATIONS })
    }
    if (method === 'GET' && path === '/journey/pilot') {
      return json(200, { ready_experiences: MOCK_PAGE7_POIS.length, featured_model_id: MOCK_PAGE7_CALIBRATIONS[0]?.model_name })
    }
    if (method === 'POST' && path === '/itineraries/preview') return json(200, MOCK_PAGE7_PLAN)
    if (method === 'POST' && path === '/chat/message') return json(200, MOCK_PAGE7_CHAT_REPLY)
    if (method === 'GET' && path === '/payments/status') {
      return json(200, { provider: 'vnpay', environment: 'sandbox', payment_live_approved: false, checkout_enabled: false })
    }
    if (method === 'POST' && path === '/bookings') {
      const payload = { id: 'bk-mock-001', status: 'awaiting_payment', hold_minutes: 15, itinerary_id: MOCK_PAGE7_PLAN.itinerary_id }
      if (idempKey) idempotencyStore.set(`${method}:${path}:${idempKey}`, { status: 201, body: payload })
      return json(201, payload)
    }

    return json(404, {
      error: { code: 'HTTP_ERROR', message: `Unhandled mock route: ${method} ${url.pathname}`, details: [], request_id: requestId },
    })
  }
}
