export const groups = [
  ['Du khách', 'Traveler', '#ff9459'],
  ['Vận hành', 'Operations', '#75dbc1'],
  ['Dịch vụ', 'Services', '#b5a4ff'],
  ['GeoAI', 'GeoAI', '#77baff'],
  ['Nguồn ngoài', 'Providers', '#f3c476'],
] as const
const api = 'apps/api/app/',
  service = api + 'services/',
  web = 'apps/web/src/',
  portal = 'apps/portal/src/'
export type Entity = {
  id: string
  vi: string
  en: string
  group: number
  src: string
  page: string
  x: number
  y: number
  z: number
}
function node(
  id: string,
  vi: string,
  en: string,
  group: number,
  src: string,
  page: string,
  x: number,
  y: number,
  z: number,
): Entity {
  return { id, vi, en, group, src, page, x, y, z }
}
export const nodes = [
  node('traveler', 'Du khách', 'Traveler', 0, web + 'main.tsx', 'platform', 45, 186, 20),
  node('web', 'Web du khách', 'Traveler app', 0, web + 'router.tsx', 'overview', 10, 123, 0),
  node(
    'map',
    'Bản đồ 3D',
    '3D city',
    0,
    web + 'components/3d/Map3DLandmarkViewer.tsx',
    'digital-twin',
    -133,
    148,
    30,
  ),
  node('trip', 'Hành trình', 'Itinerary', 0, web + 'pages/ItineraryPage.tsx', 'planning', 159, 122, -5),
  node('planui', 'Lập lịch', 'Planner UI', 0, web + 'pages/PlannerPage.tsx', 'planning', 271, 160, 42),
  node('chatui', 'Hội thoại', 'Chat UI', 0, web + 'pages/TripChatPage.tsx', 'concierge', -93, 74, 60),
  node('portal', 'Portal', 'Portal', 1, portal + 'App.tsx', 'platform', -278, 138, 15),
  node('client', 'Portal API', 'Portal API', 1, portal + 'lib/api.ts', 'api', -210, 62, -35),
  node(
    'qa',
    'Kiểm định H3',
    'Spatial QA',
    1,
    portal + 'pages/admin/AdminGeoCatalogPage.tsx',
    'guide',
    -318,
    13,
    16,
  ),
  node(
    'reviews',
    'Duyệt đánh giá',
    'Moderation',
    1,
    portal + 'pages/admin/AdminReviewsPage.tsx',
    'platform',
    -284,
    -62,
    27,
  ),
  node('quote', 'Báo giá tour', 'Tour quotes', 1, service + 'quote/quote_service.py', 'platform', -239, -126, -30),
  node('cost', 'Tính giá', 'Pricing', 1, service + 'quote/cost_engine.py', 'platform', -325, -185, -10),
  node('api', 'FastAPI', 'FastAPI', 2, api + 'api/router.py', 'api', -5, 39, 10),
  node('auth', 'Xác thực & quyền', 'Auth & RBAC', 2, api + 'api/dependencies.py', 'architecture', 254, 30, -25),
  node('logs', 'Nhật ký', 'Logging', 2, api + 'core/logging.py', 'architecture', 330, 85, -10),
  node('db', 'PostGIS', 'PostGIS', 2, api + 'models/entities.py', 'architecture', -159, -18, 26),
  node('booking', 'Đặt chỗ', 'Booking', 2, api + 'api/routes/bookings.py', 'platform', 125, 54, 66),
  node('ai', 'Trợ lý AI', 'AI Concierge', 3, service + 'm3/orchestrator.py', 'concierge', -43, -40, 47),
  node('pois', 'POI & H3', 'POI & H3', 3, service + 'catalog_hybrid_query.py', 'guide', -103, -115, -6),
  node('planner', 'Tối ưu ca', 'Slot planner', 3, service + 'm5/service.py', 'planning', 90, -36, 8),
  node('route', 'Định tuyến', 'Routing', 3, service + 'routing_service.py', 'digital-twin', 190, -94, 23),
  node('weather', 'Thời tiết', 'Weather', 3, service + 'open_meteo_service.py', 'planning', 322, -78, 5),
  node('rank', 'Xếp hạng', 'Ranking', 3, service + 'ml_ranker_service.py', 'ml', 39, -124, -12),
  node('places', 'Nguồn địa điểm', 'Places', 4, api + 'adapters/places/google_places.py', 'guide', -161, -191, 9),
  node('llm', 'Mô hình ngôn ngữ', 'Language model', 4, service + 'trip/llm.py', 'concierge', -19, -198, 30),
  node('goong', 'Goong', 'Goong', 4, api + 'adapters/routing/goong.py', 'digital-twin', 119, -184, 10),
  node('walk', 'Valhalla', 'Valhalla', 4, api + 'adapters/routing/valhalla.py', 'digital-twin', 233, -175, 40),
  node('meteo', 'Open-Meteo', 'Open-Meteo', 4, service + 'open_meteo_service.py', 'planning', 335, -160, -15),
]
const links = [
  ['traveler', 'web', 'sử dụng', 'uses'],
  ['web', 'map', 'hiển thị', 'renders'],
  ['web', 'trip', 'mở', 'opens'],
  ['web', 'chatui', 'mở', 'opens'],
  ['web', 'planui', 'mở', 'opens'],
  ['web', 'api', 'gọi', 'requests'],
  ['trip', 'api', 'truy vấn lịch', 'requests trips from'],
  ['chatui', 'api', 'nhận luồng SSE từ', 'streams from'],
  ['planui', 'api', 'yêu cầu lập lịch', 'requests plans from'],
  ['portal', 'qa', 'mở', 'opens'],
  ['portal', 'reviews', 'mở', 'opens'],
  ['portal', 'client', 'gọi', 'calls'],
  ['client', 'api', 'gửi yêu cầu', 'requests'],
  ['api', 'quote', 'xử lý báo giá', 'serves'],
  ['quote', 'cost', 'tính chi phí qua', 'calculates via'],
  ['qa', 'pois', 'kiểm tra', 'checks'],
  ['map', 'pois', 'gắn mô hình với', 'locates models using'],
  ['api', 'auth', 'kiểm tra quyền', 'checks permissions via'],
  ['api', 'logs', 'ghi yêu cầu', 'logs requests to'],
  ['api', 'ai', 'chuyển hội thoại', 'routes chat to'],
  ['api', 'booking', 'nhận yêu cầu', 'routes requests to'],
  ['api', 'pois', 'truy vấn', 'queries'],
  ['api', 'planner', 'yêu cầu phương án', 'requests schedules from'],
  ['api', 'route', 'yêu cầu ETA', 'requests ETA from'],
  ['ai', 'llm', 'sử dụng khi cấu hình', 'optionally uses'],
  ['ai', 'pois', 'tìm ứng viên', 'retrieves candidates from'],
  ['ai', 'planner', 'gửi ràng buộc', 'passes constraints to'],
  ['ai', 'rank', 'tham khảo thứ hạng', 'consumes candidate ranks from'],
  ['pois', 'db', 'đọc dữ liệu', 'reads'],
  ['places', 'pois', 'bổ sung dữ liệu', 'supplies'],
  ['planner', 'pois', 'kiểm tra ca', 'checks slots at'],
  ['planner', 'route', 'kiểm tra chặng', 'checks legs via'],
  ['planner', 'weather', 'xét bối cảnh', 'accounts for'],
  ['booking', 'db', 'ghi giao dịch', 'persists transactions in'],
  ['route', 'goong', 'định tuyến xe', 'routes vehicles via'],
  ['route', 'walk', 'tìm đường đi bộ', 'routes pedestrians via'],
  ['weather', 'meteo', 'lấy dự báo từ', 'loads forecasts from'],
]
export const edges = links.map(([from, to, vi, en]) => ({ from, to, vi, en }))
export const entity = (id: string) => nodes.find((n) => n.id === id)!

// Use the same extent for the SVG fallback and for framing a group in 3D.
export function frame(ids?: Set<string>) {
  const visible = ids ? nodes.filter((n) => ids.has(n.id)) : nodes
  const x = visible.map((n) => n.x),
    y = visible.map((n) => n.y)
  const left = Math.min(...x),
    right = Math.max(...x)
  const bottom = Math.min(...y),
    top = Math.max(...y)
  return {
    x: (left + right) / 2,
    y: (bottom + top) / 2 - 6,
    width: right - left + 122,
    height: top - bottom + 108,
  }
}
