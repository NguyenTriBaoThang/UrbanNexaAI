export interface ArchNode {
  id: string
  label: string
  sub: string
  x: number
  y: number
  w: number
  h: number
  tone: 'client' | 'api' | 'logic' | 'ml' | 'data'
  responsibility: string
  technology: string
  input: string
  output: string
  location: string
}

export interface Entity {
  name: string
  table: string
  note: string
  fields: string[]
}

export interface TreeNode {
  name: string
  note?: string
  children?: TreeNode[]
}

function build(vi: boolean) {
  const t = (v: string, e: string) => (vi ? v : e)
  /* ───────────────────────── Architecture ───────────────────────── */

  const ARCH_NODES: ArchNode[] = [
    {
      id: 'web',
      label: t('Web du khách', 'Web client'),
      sub: 'React · TypeScript · Vite · Three.js',
      x: 60,
      y: 16,
      w: 400,
      h: 58,
      tone: 'client',
      responsibility: t(
        'Khám phá thành phố 3D, trò chuyện với trợ lý, lập lịch theo từng bước, xem tuyến trên Goong JS hoặc Leaflet, so sánh phiên bản và thanh toán.',
        'Traveler-facing application: 3D city hero, AI chat concierge, multi-step planner wizard, interactive Goong JS and Leaflet maps, itinerary timeline, version comparison, and checkout.',
      ),
      technology: t(
        'React 19, TypeScript, Vite 8, Three.js, Goong JS và Leaflet',
        'React 19, TypeScript, Vite 8, Three.js, Goong JS and Leaflet',
      ),
      input: t(
        'Thao tác người dùng, phản hồi REST và sự kiện SSE',
        'User interactions, REST responses, Server-Sent Events',
      ),
      output: t(
        'Yêu cầu REST, đăng ký luồng SSE, lịch trình và cảnh 3D',
        'REST requests, SSE subscriptions, rendered itinerary & 3D scene',
      ),
      location: 'apps/web/src',
    },
    {
      id: 'portal',
      label: t('Cổng đối tác và điều hành', 'Partner & Operator Portal'),
      sub: t('React 19 · Tailwind · Nhiều tổ chức', 'React 19 · Tailwind · Multi-tenant'),
      x: 500,
      y: 16,
      w: 420,
      h: 58,
      tone: 'client',
      responsibility: t(
        'Đối tác, điều hành tour và quản trị viên xếp ca, cấu hình bảng giá, lập báo giá, kiểm soát biên lợi nhuận và đối soát.',
        'Operational workspace for Experience Providers, B2B Tour Operators, and Admins: slot scheduling, rate-card configuration, quote optimizer, margin guards, and supplier reconciliation.',
      ),
      technology: t(
        'React 19, TypeScript, Tailwind CSS, biểu tượng Lucide',
        'React 19, TypeScript, Tailwind CSS, Lucide icons',
      ),
      input: t(
        'Thông tin đăng nhập, bảng giá và yêu cầu báo giá',
        'Partner credentials, rate cards, quote parameters',
      ),
      output: t(
        'Báo giá doanh nghiệp, bảng giá mới và thay đổi sức chứa',
        'B2B quotes, rate card updates, slot capacity modifications',
      ),
      location: 'apps/portal/src',
    },
    {
      id: 'api',
      label: t('Cổng FastAPI', 'FastAPI gateway'),
      sub: t('REST · SSE · Pydantic v2 · RBAC', 'REST · SSE · Pydantic v2 · RBAC'),
      x: 40,
      y: 112,
      w: 880,
      h: 58,
      tone: 'api',
      responsibility: t(
        'Kiểm tra yêu cầu bằng Pydantic, phân quyền theo bốn vai trò, quản lý cookie phiên và JWT RS256, truyền tiến độ lập chuyến qua SSE.',
        'Central API gateway: validates requests with Pydantic v2, enforces 4-tier RBAC dependencies (Traveler, Provider, Operator, Admin), handles session cookies & RS256 JWTs, streams trip generation via SSE.',
      ),
      technology: 'Python 3.12/3.13, FastAPI, Pydantic v2, Starlette SSE',
      input: t(
        'Yêu cầu HTTP kèm cookie phiên hoặc mã Bearer',
        'HTTP requests with session cookie or Bearer token',
      ),
      output: t(
        'JSON, luồng sự kiện SSE và lỗi theo RFC 7807',
        'JSON responses, SSE event streams, RFC 7807 error envelopes',
      ),
      location: 'apps/api/app/api/routes',
    },
    {
      id: 'catalog',
      label: t('Tra cứu địa điểm', 'Catalog & search'),
      sub: t('Bộ lọc · Tìm kiếm E5', 'filters · E5 semantic'),
      x: 40,
      y: 214,
      w: 165,
      h: 64,
      tone: 'logic',
      responsibility: t(
        'Lọc địa điểm, trải nghiệm và ca theo sở thích, thời gian, ngân sách, số người và bán kính. Có thể xếp theo độ tương đồng ngữ nghĩa đa ngôn ngữ.',
        'Lists POIs, experiences and slots, applies intent, time, budget, group and radius filters, and optionally ranks by multilingual semantic similarity.',
      ),
      technology: 'SQLAlchemy 2, PostGIS, sentence-transformers (multilingual-e5-base)',
      input: t('Tham số tìm kiếm và giới hạn không gian', 'Query parameters, spatial bounds'),
      output: t(
        'Trải nghiệm có ca đang mở và số chỗ được báo cáo',
        'Experiences with active slots & reported availability',
      ),
      location: 'apps/api/app/services/experience_service.py, e5_search_service.py',
    },
    {
      id: 'planner',
      label: t('Bộ lập lịch', 'Trip planner'),
      sub: t('Kiểm tra · Xếp ca', 'checks · scheduling'),
      x: 220,
      y: 214,
      w: 165,
      h: 64,
      tone: 'logic',
      responsibility: t(
        'Loại ứng viên không phù hợp, chọn ca sớm nhất có thể tham gia, chèn chặng di chuyển, giữ điểm đã khóa và đánh dấu các điểm cần xác nhận.',
        'Builds an ordered itinerary: filters infeasible candidates, schedules the earliest feasible slot, inserts travel legs, preserves locked stops, and labels each stop feasible or tentative.',
      ),
      technology: t(
        'Thuật toán theo quy tắc bằng Python',
        'Pure Python, deterministic heuristic (no LLM in the loop)',
      ),
      input: t(
        'PlanRequest gồm khoảng thời gian, nhóm, ngân sách, sở thích và điểm đã khóa',
        'PlanRequest: window, group, budget, intents, locked stops',
      ),
      output: t(
        'PlanResponse gồm điểm dừng, tuyến, giải thích và mã lý do',
        'PlanResponse: stops, routes, explanation, reason codes',
      ),
      location: 'apps/api/app/services/planner_service.py, planner_engine.py',
    },
    {
      id: 'replan',
      label: t('Điều chỉnh lịch', 'Replanner'),
      sub: t('Sự kiện · Đề xuất', 'events · proposals'),
      x: 400,
      y: 214,
      w: 165,
      h: 64,
      tone: 'logic',
      responsibility: t(
        'Khi có SLOT_CANCELLED hoặc WEATHER_ALERT, dịch vụ tìm và xếp hạng các phương án thay thế, rồi lưu phiên bản mới khi khách chấp nhận.',
        'Reacts to SLOT_CANCELLED and WEATHER_ALERT events, queries database for feasible alternatives, ranks replacements, and writes a new immutable version on acceptance.',
      ),
      technology: t('Python và SQLAlchemy xử lý theo sự kiện', 'Python service over SQLAlchemy, event-driven'),
      input: t('Mã sự kiện và trạng thái lịch hiện tại', 'Event id, active itinerary state'),
      output: t('Đề xuất thay đổi và phiên bản hành trình mới', 'Replan proposals, updated itinerary version'),
      location: 'apps/api/app/services/replanning_service.py',
    },
    {
      id: 'operator',
      label: t('Bộ báo giá', 'Quoting engine'),
      sub: t('Giá · Biên lợi nhuận', 'rates · margin guard'),
      x: 580,
      y: 214,
      w: 165,
      h: 64,
      tone: 'logic',
      responsibility: t(
        'Tổng hợp chi phí nhà cung cấp, ước tính khả năng khách chấp nhận, kiểm tra biên lợi nhuận tối thiểu và đối soát sau tour.',
        'B2B tour quoting: calculates cost rollups from supplier rate cards, models client win probability, enforces corporate margin floors, and performs post-tour reconciliation.',
      ),
      technology: t(
        'Dịch vụ Python, ma trận giá và ngưỡng lợi nhuận',
        'Python service, rate-card matrix, margin guardrail',
      ),
      input: t(
        'Số người, lịch tour, hạng khách và mức giảm giá',
        'Group size, tour itinerary, client tier, discount',
      ),
      output: t(
        'Báo giá, xác suất chấp nhận và kết quả kiểm tra lợi nhuận',
        'Quote proposals, win probability, margin audit status',
      ),
      location: 'apps/api/app/services/quote/',
    },
    {
      id: 'llm',
      label: t('Xử lý câu lệnh', 'Prompt runner'),
      sub: t('20 quy trình', '20 workflows'),
      x: 760,
      y: 214,
      w: 160,
      h: 64,
      tone: 'ml',
      responsibility: t(
        'Chạy 20 mẫu lệnh phiên bản 3.2.0 trên mô hình tương thích OpenAI, kiểm tra cấu trúc kết quả và dùng quy tắc dự phòng khi thiếu khóa API.',
        'Executes the 20 catalog v3.2.0 prompts against OpenAI-compatible LLMs with structured output validation; falls back to deterministic heuristics when no API key is set.',
      ),
      technology: t(
        'Mẫu Markdown v3.2.0 và StructuredOutputProvider',
        'Versioned markdown prompts v3.2.0, StructuredOutputProvider',
      ),
      input: t(
        'Ràng buộc, danh sách ứng viên và ngữ cảnh chuyến đi',
        'Constraints text, candidate lists, itinerary context',
      ),
      output: t('Dữ liệu có cấu trúc đã được Pydantic kiểm tra', 'Validated Pydantic structured output'),
      location: 'apps/api/app/prompts/v3_2_0/, app/services/prompt_service.py',
    },
    {
      id: 'routing',
      label: t('Định tuyến', 'Routing adapter'),
      sub: t('Goong · Valhalla', 'Goong · Valhalla'),
      x: 40,
      y: 312,
      w: 200,
      h: 64,
      tone: 'logic',
      responsibility: t(
        'Tính độ dài, thời gian và đường đi cho từng chặng. Mỗi ước tính có thời điểm tính, hạn hiệu lực và nguồn dữ liệu.',
        'Computes road distance, travel duration and encoded polylines per leg. ETAs carry calculation time, expiry timestamp, and data source.',
      ),
      technology: t(
        'Goong Directions, Geocoding và Valhalla khi có cấu hình đi bộ',
        'Goong Directions, Geocoding and optional Valhalla pedestrian routing',
      ),
      input: t(
        'Tọa độ đầu và cuối, phương tiện di chuyển',
        'Origin/destination coords, travel mode (motorcycle, car, walk)',
      ),
      output: t(
        'RouteLeg gồm distance_m, duration_min, polyline, eta_valid_until',
        'RouteLeg with distance_m, duration_min, polyline, eta_valid_until',
      ),
      location: 'apps/api/app/services/routing_service.py',
    },
    {
      id: 'ranker',
      label: t('Xếp hạng', 'Candidate ranker'),
      sub: t('15 đặc trưng', '15 features · baseline'),
      x: 260,
      y: 312,
      w: 200,
      h: 64,
      tone: 'ml',
      responsibility: t(
        'Phân thứ tự khi nhiều ứng viên cùng đáp ứng ca sớm nhất. Mặc định dùng rule-baseline-v1. XGBoost đang thử nghiệm.',
        'Breaks ties among feasible candidates at the earliest available time. Default production active model is rule-baseline-v1; XGBoost model is quarantined as an experimental pilot.',
      ),
      technology: t(
        'rule-baseline-v1 mặc định và XGBRanker thử nghiệm',
        'rule-baseline-v1 (default) / XGBRanker (ranker-features-v2)',
      ),
      input: t('15 đặc trưng của mỗi ứng viên', '15 candidate feature rows'),
      output: t(
        'Điểm xếp hạng tương đối sau khi kiểm tra tính khả thi',
        'Relative rank scores (never overrides feasibility)',
      ),
      location: 'apps/api/app/services/ml_ranker_service.py, ranker_features.py',
    },
    {
      id: 'quotewin',
      label: t('Dự báo chốt giá', 'Quote win model'),
      sub: t('Dữ liệu thử nghiệm', '18 features · pilot data'),
      x: 480,
      y: 312,
      w: 200,
      h: 64,
      tone: 'ml',
      responsibility: t(
        'Dự báo khả năng khách chấp nhận báo giá từ 18 đặc trưng như mùa, quy mô đoàn và biên lợi nhuận. Kết quả kiểm thử hồi cứu ghi nhận mức tăng lợi nhuận 9,5% với ràng buộc MarginGuard.',
        'Predicts client quote acceptance probability across 18 features (lead time, margin, season, group size). Backtest shows +9.5% profit gain; bounded by MarginGuard.',
      ),
      technology: t(
        'Bộ phân loại nhị phân XGBoost (binary:logistic, quote-win-features-v1)',
        'XGBoost binary classifier (binary:logistic, quote-win-features-v1)',
      ),
      input: t('18 tham số của báo giá', '18 quote feature parameters'),
      output: t('Xác suất P(win) từ 0 đến 1', 'P(win) win probability score (0.0 to 1.0)'),
      location: 'apps/api/app/services/quote/win_model.py, models/quote-win/',
    },
    {
      id: 'meshy',
      label: t('Tạo mô hình 3D', '3D Meshy worker'),
      sub: t('Tác vụ Meshy', 'generative mesh pipeline'),
      x: 700,
      y: 312,
      w: 220,
      h: 64,
      tone: 'logic',
      responsibility: t(
        'Gửi mô tả hoặc ảnh tới Meshy, theo dõi tác vụ, lưu bộ nhớ đệm và hiệu chỉnh vị trí địa danh 3D.',
        'Background pipeline connecting to Meshy API for text/image-to-3D asset generation; manages task polling, local caching, and 3D landmark calibration.',
      ),
      technology: t(
        'HTTP bất đồng bộ, Meshy API và bộ nhớ đệm GLB',
        'Async HTTP, Meshy API client, GLB asset cache',
      ),
      input: t('Mô tả hoặc ảnh địa danh', 'Prompt description or landmark reference image'),
      output: t(
        'Mô hình GLB đã tối ưu cùng thông số hiệu chỉnh',
        'Optimized GLB 3D model with calibration transform',
      ),
      location: 'apps/api/app/services/meshy_service.py',
    },
    {
      id: 'db',
      label: 'PostgreSQL 16 + PostGIS 3.4',
      sub: t('Alembic · Khóa từng dòng · Báo giá và nhật ký', 'Alembic · row locks · quotes & audit trail'),
      x: 40,
      y: 410,
      w: 880,
      h: 58,
      tone: 'data',
      responsibility: t(
        'Lưu hình học địa điểm, trải nghiệm, ca, lịch trình, phiên bản, báo giá doanh nghiệp, bảng giá, đặt chỗ và nhật ký kiểm toán.',
        'Primary source of truth: POIs with spatial geometry, experiences, capacity slots, itineraries, version snapshots, B2B quotes & rate cards, bookings, and full audit logs.',
      ),
      technology: t(
        'PostgreSQL 16, PostGIS 3.4, SQLAlchemy 2 và Alembic',
        'PostgreSQL 16, PostGIS 3.4, SQLAlchemy 2, Alembic (30 revisions: 0001 to 0030)',
      ),
      input: t('Truy vấn ORM và giao dịch ghi dữ liệu', 'ORM queries and transactional writes'),
      output: t(
        'Bản ghi quan hệ và không gian, khóa từng dòng',
        'Persistent relational & spatial records, row-level locks',
      ),
      location: 'apps/api/app/models/entities.py, apps/api/migrations/versions/',
    },
  ]

  const ARCH_EDGES: [string, string][] = [
    ['web', 'api'],
    ['portal', 'api'],
    ['api', 'catalog'],
    ['api', 'planner'],
    ['api', 'replan'],
    ['api', 'operator'],
    ['api', 'llm'],
    ['api', 'meshy'],
    ['planner', 'routing'],
    ['planner', 'ranker'],
    ['replan', 'ranker'],
    ['operator', 'quotewin'],
  ]

  /* ───────────────────────── Data model ───────────────────────── */

  const ENTITIES: Entity[] = [
    {
      name: t('Địa điểm', 'POI'),
      table: 'pois',
      note: t(
        'Vị trí có tọa độ PostGIS. Giờ mở cửa của địa điểm khác với giờ tổ chức hoạt động.',
        'A physical place with a PostGIS point. Existing and being open says nothing about what can be done there.',
      ),
      fields: ['name', 'district', 'latitude / longitude', 'geom', 'verification_status'],
    },
    {
      name: t('Trải nghiệm', 'Experience'),
      table: 'experiences',
      note: t(
        'Hoạt động tại một địa điểm, có đơn vị tổ chức, nhãn sở thích, thời lượng và giá.',
        'An activity hosted at a POI by a provider, with intent tags, duration and price.',
      ),
      fields: ['poi_id', 'provider_id', 'intent_tags', 'is_hands_on', 'is_indoor', 'duration_min', 'price_vnd'],
    },
    {
      name: t('Ca trải nghiệm', 'ExperienceSlot'),
      table: 'experience_slots',
      note: t(
        'Buổi cụ thể có ngày giờ, sức chứa và số chỗ còn lại. Lịch trình tham chiếu ca này khi xếp hoạt động.',
        'A dated session of an experience with capacity and reported availability. This is what an itinerary stop actually consumes.',
      ),
      fields: ['start_at', 'end_at', 'capacity_total', 'available_reported', 'status', 'version'],
    },
    {
      name: t('Lịch trình', 'Itinerary'),
      table: 'itineraries',
      note: t(
        'Kế hoạch theo thời gian, nhóm và ngân sách, kèm phiên bản lưu và mã chia sẻ.',
        'A plan for a time window, group and budget, with immutable versions and a share token.',
      ),
      fields: ['start_time', 'return_deadline', 'group_size', 'budget_vnd', 'current_version', 'share_token'],
    },
    {
      name: t('Điểm dừng', 'ItineraryStop'),
      table: 'itinerary_stops',
      note: t(
        'Liên kết lịch trình với trải nghiệm, ca và địa điểm theo thứ tự ghé.',
        'One ordered stop linking an itinerary to an experience, a slot and a POI.',
      ),
      fields: ['stop_order', 'arrival_at', 'cost_vnd', 'is_locked'],
    },
    {
      name: t('Đặt chỗ', 'Booking'),
      table: 'bookings',
      note: t(
        'Lượt giữ chỗ có hạn, quyết định của đối tác và giao dịch thanh toán.',
        'A seat hold on a slot with expiry, a provider decision and payment transactions.',
      ),
      fields: ['slot_id', 'quantity', 'status', 'hold_expires_at', 'amount_vnd'],
    },
    {
      name: t('Đơn vị lữ hành', 'OperatorOrg'),
      table: 'operator_orgs',
      note: t(
        'Doanh nghiệp đăng ký vận hành tour, có ngưỡng lợi nhuận và thông tin thanh toán.',
        'A registered B2B tour operator organization with margin guard thresholds and billing details.',
      ),
      fields: ['name', 'license_number', 'margin_floor_pct', 'is_active'],
    },
    {
      name: t('Bảng giá', 'RateCard'),
      table: 'rate_cards',
      note: t(
        'Giá hợp đồng theo quy mô đoàn cho trải nghiệm, vận chuyển, hướng dẫn viên và khách sạn.',
        'Supplier contract rates for experiences, transport, guides, and hotels with tiered volume pricing.',
      ),
      fields: ['operator_id', 'supplier_id', 'service_type', 'unit_cost_vnd', 'valid_from', 'valid_to'],
    },
    {
      name: t('Báo giá', 'Quote'),
      table: 'quotes',
      note: t(
        'Báo giá tour cho một đoàn, có tối ưu biên lợi nhuận và mã chia sẻ công khai.',
        'A B2B tour quotation generated for a client group with dynamic margin optimization and public share token.',
      ),
      fields: ['operator_id', 'client_name', 'total_cost_vnd', 'final_price_vnd', 'margin_pct', 'p_win', 'status'],
    },
    {
      name: t('Tác vụ Meshy', 'MeshyJob'),
      table: 'meshy_jobs',
      note: t(
        'Theo dõi quá trình tạo mô hình từ lúc gửi mô tả đến khi lưu tệp GLB.',
        'A 3D generative reconstruction job tracked from prompt submission to GLB artifact caching.',
      ),
      fields: ['task_id', 'prompt', 'status', 'progress', 'glb_path', 'created_at'],
    },
  ]

  /* ───────────────────────── Technical decisions ───────────────────────── */

  const DECISIONS = [
    {
      component: t('LLM (bộ lệnh v3.2.0)', 'LLM (Catalog v3.2.0)'),
      owns: t('Hiểu ngôn ngữ và giải thích kết quả.', 'Natural language understanding and explanations.'),
      detail: t(
        'Trích xuất ràng buộc, định dạng đề xuất thay thế và giải thích bằng nhiều ngôn ngữ. Pydantic kiểm tra đầu ra của 20 quy trình.',
        'Extracts constraints from chat across 20 specialized workflows, formats structured replacement proposals, and generates multilingual explanations. Outputs are strictly schema-validated via Pydantic.',
      ),
      never: t(
        'Địa điểm, tọa độ, ca và giá phải có nguồn. Bộ lập lịch quyết định tính khả thi.',
        'Never invents places, coordinates, slots or prices, and is never invoked during core itinerary scheduling.',
      ),
      where: 'app/prompts/v3_2_0/, app/services/prompt_service.py',
    },
    {
      component: t('Bộ lập lịch', 'Deterministic Planner'),
      owns: t('Kiểm tra ràng buộc và thứ tự ghé.', 'Feasibility constraints and itinerary sequencing.'),
      detail: t(
        'Kiểm tra giờ hoạt động, hạn trở về, sức chứa, quy mô nhóm và ngân sách. Đánh dấu ca chưa rõ số chỗ, giữ điểm đã khóa và hỗ trợ khôi phục phiên bản.',
        'Enforces hard constraints: operating windows, return deadlines, slot capacities, group size, and user budget. Unreported capacity marks the stop tentative. Supports locked stops and atomic version restore.',
      ),
      never: t(
        'Dùng quy tắc xác định để kiểm tra tính khả thi.',
        'Never relies on an LLM or probabilistic model to determine feasibility.',
      ),
      where: 'app/services/planner_engine.py, app/api/routes/trips.py',
    },
    {
      component: t('Xếp hạng bằng học máy', 'ML Candidate Ranker'),
      owns: t('Phân thứ tự các ứng viên ngang điểm.', 'Tie-breaking candidate order.'),
      detail: t(
        'Dùng 15 đặc trưng để xếp các ứng viên trong ca khả thi sớm nhất. Mặc định dùng rule-baseline-v1.',
        'Breaks ties among candidates at the earliest feasible time slot using 15 deterministic features. Quarantined in staging; production defaults to rule-baseline-v1.',
      ),
      never: t(
        'Giữ nguyên các bộ lọc bắt buộc. Khi thiếu mô hình, hệ thống dùng quy tắc dự phòng.',
        'Cannot override hard feasibility filters; fallback heuristics activate automatically if model files are absent.',
      ),
      where: 'app/services/ml_ranker_service.py, app/services/ranker_features.py',
    },
    {
      component: t('Báo giá và lợi nhuận', 'B2B Quoting & Margin Guard'),
      owns: t('Lập báo giá và bảo vệ lợi nhuận.', 'Tour operator quotation and margin protection.'),
      detail: t(
        'Tổng hợp bảng giá nhà cung cấp, dự đoán xác suất chốt và cảnh báo khi yêu cầu giảm giá vi phạm ngưỡng.',
        'Calculates cost rollups from supplier rate cards, models client win probability, and enforces corporate margin floors. Alerts if requested discounts breach safety thresholds.',
      ),
      never: t(
        'Báo giá dưới ngưỡng lợi nhuận cần quản trị viên cho phép.',
        'Never permits price quotation below the operator margin floor without explicit admin override.',
      ),
      where: 'app/services/quote/margin_guard.py, app/services/quote/pricing_optimizer.py',
    },
    {
      component: t('Tìm kiếm ngữ nghĩa E5', 'Semantic Search (E5)'),
      owns: t('Truy xuất ứng viên đa ngôn ngữ.', 'Multilingual vector candidate retrieval.'),
      detail: t(
        'Mô hình multilingual-e5-base tạo vectơ trên CPU tại máy chủ.',
        'Multilingual-e5-base embeddings run locally on CPU, ensuring zero traveler query leakage to external cloud APIs.',
      ),
      never: t(
        'Chỉ hỗ trợ truy xuất, không quyết định giá hoặc tính khả thi.',
        'Does not decide schedule feasibility or pricing.',
      ),
      where: 'app/services/e5_search_service.py',
    },
    {
      component: t('Phiên và phân quyền', 'Session Security & RBAC'),
      owns: t('Xác thực và kiểm soát truy cập.', 'Authentication, identity, and authorization.'),
      detail: t(
        'Dùng Argon2id, JWT RS256, cookie HttpOnly, TOTP và bốn vai trò du khách, đối tác, điều hành, quản trị.',
        'Argon2id password hashing, RS256 JWT tokens, secure HTTP-only session cookies, TOTP MFA, and 4-tier RBAC (Traveler, Provider, Operator, Admin).',
      ),
      never: t(
        'Mật khẩu được băm, bí mật dùng chung được mã hóa.',
        'Never stores plaintext passwords or shared secrets unencrypted.',
      ),
      where: 'app/api/permissions.py, app/services/rbac_service.py',
    },
    {
      component: t('Cơ sở dữ liệu', 'Database (PostgreSQL + PostGIS)'),
      owns: t('Quản lý dữ liệu gốc.', 'Single source of truth.'),
      detail: t(
        'Alembic quản lý thay đổi dữ liệu quan hệ và không gian. Khóa từng dòng bảo vệ lượt giữ chỗ. Kiểm tra phiên bản giúp tránh ghi đè sức chứa.',
        'Relational data and spatial geometries managed across 30 Alembic migrations. Row-level locks safeguard seat holds, and optimistic concurrency protects slot capacity edits.',
      ),
      never: t(
        'Kiểm tra cấu trúc kết quả dự báo trước khi ghi.',
        'Model predictions are never written directly to production tables without schema validation.',
      ),
      where: 'app/models/entities.py, apps/api/migrations/versions/',
    },
  ]

  /* ───────────────────────── Repository explorer ───────────────────────── */

  const REPO_TREE: TreeNode[] = [
    {
      name: 'apps',
      note: t('Ứng dụng và dịch vụ', 'Applications and services'),
      children: [
        {
          name: 'api',
          note: t('Dịch vụ FastAPI', 'FastAPI backend service'),
          children: [
            {
              name: 'app',
              note: t('Gói lõi của ứng dụng', 'Application core package'),
              children: [
                {
                  name: 'api/routes',
                  note: t(
                    'Nhóm đường dẫn quản trị, xác thực, đặt chỗ, danh mục, hội thoại, học máy, 3D, báo giá và chuyến đi',
                    'Router modules (admin, auth, bookings, catalog, chat, ml, models_3d, operator_quotes, trips, etc.)',
                  ),
                },
                {
                  name: 'services',
                  note: t(
                    'Lập và điều chỉnh lịch, báo giá, xếp hạng, tìm kiếm E5, dự báo ngập, định tuyến, thanh toán',
                    'Planner, replanning, quote engine, ranker, E5 search, flood model, routing, payments',
                  ),
                },
                {
                  name: 'models',
                  note: t(
                    'Thực thể SQLAlchemy (entities.py, quote_entities.py)',
                    'SQLAlchemy entities (entities.py, quote_entities.py)',
                  ),
                },
                {
                  name: 'prompts',
                  note: t(
                    '20 quy trình phiên bản v3_2_0 và manifest.json',
                    'Versioned prompt catalog v3_2_0 (20 specialized workflows) with manifest.json',
                  ),
                },
                {
                  name: 'schemas',
                  note: t(
                    'Hợp đồng yêu cầu và phản hồi Pydantic v2',
                    'Pydantic v2 request and response contracts',
                  ),
                },
                {
                  name: 'adapters',
                  note: t(
                    'Kết nối mô hình ngôn ngữ và dịch vụ ngoài',
                    'LLM provider adapters and external service clients',
                  ),
                },
              ],
            },
            { name: 'migrations', note: t('Các phiên bản lược đồ Alembic', 'Alembic schema migrations') },
            {
              name: 'scripts',
              note: t(
                'Nạp dữ liệu mẫu, xử lý tác vụ nền, tải E5 và nhập địa điểm',
                'seed_db, worker (outbox), download_e5_model, place import',
              ),
            },
            {
              name: 'tests',
              note: t(
                'Kiểm thử đơn vị, tích hợp và hợp đồng bằng pytest',
                '766+ passing pytest unit, integration, and contract tests',
              ),
            },
          ],
        },
        {
          name: 'web',
          note: t(
            'Ứng dụng du khách dùng React, TypeScript và Vite',
            'React + TypeScript + Vite traveler web application',
          ),
          children: [
            { name: 'src/components/3d', note: 'CityHero3D, Map3DLandmarkViewer, TiltCard3D' },
            {
              name: 'src/pages',
              note: t(
                'Trang chủ, trò chuyện, khám phá, lập và so sánh lịch, hồ sơ, thanh toán',
                'Home, Chat, Explore, Planner, Itinerary, Compare, Profile, Checkout',
              ),
            },
          ],
        },
        {
          name: 'portal',
          note: t(
            'Cổng đối tác và điều hành theo tổ chức dùng React 19 và Tailwind',
            'React 19 + Tailwind multi-tenant Partner & Operator workspace',
          ),
          children: [
            {
              name: 'src/pages',
              note: t(
                'Tổng quan, bảng giá, báo giá, ca và đối soát',
                'Dashboard, Rate Cards, Quotes, Slots, Reconciliation',
              ),
            },
          ],
        },
        {
          name: 'models_3d',
          note: t('Dữ liệu hiệu chỉnh địa danh và mô hình GLB', '3D landmark calibration and GLB meshes'),
        },
      ],
    },
    {
      name: 'assets',
      note: t('Ảnh màn hình, sơ đồ kiến trúc và biểu trưng', 'Screenshots, architecture diagrams, and logos'),
    },
    {
      name: 'data',
      note: t(
        'Địa điểm mẫu, dữ liệu xếp hạng, báo cáo ngập gốc và nhãn thử nghiệm',
        'Seed places JSON, ranking dataset, raw flood reports, and experimental labels',
      ),
    },
    {
      name: 'docs',
      note: t(
        'Hợp đồng API, từ điển dữ liệu, quyết định kiến trúc, cài đặt, triển khai và vận hành',
        'M0 contracts & ops (TECHNICAL_DOCUMENT, API_CONTRACT, DATA_DICTIONARY, adr/, SETUP, DEPLOYMENT, RUNBOOK)',
      ),
    },
    {
      name: 'docs-site',
      note: t(
        'Trang tài liệu kỹ thuật tĩnh dùng React và Vite trên GitHub Pages',
        'GitHub Pages technical documentation website (React + Vite static SPA)',
      ),
    },
    {
      name: 'models',
      note: t(
        'Mô hình xếp hạng, báo giá, E5 và rủi ro ngập. Git bỏ qua các tệp trọng số.',
        'Model artifact directories (ai-ranker, quote-win, e5, flood-risk); weights git-ignored',
      ),
    },
    {
      name: 'scripts',
      note: t(
        'Tiện ích sao lưu, phục hồi, kiểm tra nhanh và tải dữ liệu',
        'Database backup/restore, smoke test, download utilities',
      ),
    },
    {
      name: '.github/workflows',
      note: t('Kiểm thử CI, commitlint và deploy-pages.yml', 'CI test suites, commitlint, and deploy-pages.yml'),
    },
    { name: 'docker-compose.yml', note: 'FastAPI, Web, Portal, PostgreSQL 16 PostGIS, Redis' },
  ]

  /* ───────────────────────── Platform ───────────────────────── */

  const PLATFORM = [
    {
      role: t('Du khách', 'Traveler'),
      route: 'traveler',
      items: [
        [
          t('Khám phá trải nghiệm', 'Discover experiences'),
          t(
            'Lọc theo sở thích, ngân sách, số người và bán kính hoặc tìm kiếm ngữ nghĩa với multilingual-e5.',
            'Explore page with intent, budget, group and radius filters; semantic search mode with multilingual-e5.',
          ),
        ],
        [
          t('Trợ lý AI', 'AI Concierge'),
          t(
            'Trò chuyện để xác định ràng buộc rồi tạo lịch theo quy tắc.',
            'Conversational chat with constraint extraction and one-click deterministic itinerary generation.',
          ),
        ],
        [
          t('Lịch trình và thời gian', 'Itinerary & Timeline'),
          t(
            'Xem thời gian từng chặng, chia sẻ liên kết, xuất PDF và so sánh phiên bản.',
            'Full timeline, travel duration per leg, shareable URL, PDF export, and version comparison.',
          ),
        ],
        [
          t('Chuyến đi đã lưu', 'Saved Trips & Versions'),
          t(
            'Xem lịch sử, đối chiếu thay đổi và khôi phục phiên bản.',
            'Browse itinerary history, inspect snapshot changes, and perform atomic rollback.',
          ),
        ],
        [
          t('Giữ chỗ và thanh toán', 'Seat Holds & Payments'),
          t(
            'Theo dõi hạn giữ chỗ, chờ đối tác chấp nhận và thanh toán qua VNPay hoặc MoMo.',
            'Row-locked seat holds with countdown expiry, provider acceptance, and VNPay/MoMo checkout.',
          ),
        ],
        [
          t('Đánh giá và góp ý', 'Reviews & Feedback'),
          t(
            'Chấm từ 1 đến 5 sao và gửi nhận xét. Hệ thống phân loại phản hồi.',
            'Submit 1-5 star ratings and reviews; automated feedback labeling for continuous improvement.',
          ),
        ],
      ],
    },
    {
      role: t('Đối tác trải nghiệm', 'Experience Provider'),
      route: 'provider',
      items: [
        [
          t('Quản lý trải nghiệm', 'Manage experiences'),
          t(
            'Tạo, cập nhật và gửi duyệt trải nghiệm cùng địa điểm.',
            'Create, update and publish experiences and POIs through the moderation queue.',
          ),
        ],
        [
          t('Quản lý ca', 'Manage capacity slots'),
          t(
            'Mở ca, đặt số chỗ và đóng ca có kiểm tra phiên bản để tránh ghi đè.',
            'Open slots, set seat capacity, or close sessions with optimistic concurrency locking.',
          ),
        ],
        [
          t('Gửi minh chứng', 'Evidence submission'),
          t(
            'Tải giấy phép kinh doanh hoặc tài liệu xác minh địa điểm để quản trị viên xét duyệt.',
            'Upload business licenses or location verification documents for administrative review.',
          ),
        ],
        [
          t('Duyệt đặt chỗ', 'Booking approvals'),
          t(
            'Xem yêu cầu giữ chỗ, chấp nhận, từ chối và xử lý hủy.',
            'Review incoming seat holds, accept or reject booking requests, and manage cancellations.',
          ),
        ],
        [
          t('Trợ lý quản lý ca', 'Slot assistant'),
          t(
            'Chỉnh ca bằng lời nhắn, xem trước và xác nhận bằng mã có chữ ký trong 5 phút.',
            'Natural-language slot adjustments with preview and cryptographic signed 5-minute confirmation tokens.',
          ),
        ],
      ],
    },
    {
      role: t('Điều hành tour', 'B2B Tour Operator'),
      route: 'operator',
      items: [
        [
          t('Lập báo giá tour', 'Tour Quoting Engine'),
          t(
            'Tự động cộng chi phí cho tour doanh nghiệp một hoặc nhiều ngày.',
            'Build customized multi-day or single-day corporate tour quotes with automated cost rollups.',
          ),
        ],
        [
          t('Quản lý bảng giá', 'Rate-card Management'),
          t(
            'Cập nhật đơn giá vận chuyển, hướng dẫn viên, trải nghiệm và lưu trú theo hợp đồng.',
            'Maintain contracted supplier rates for transport, guides, experiences, and accommodations.',
          ),
        ],
        [
          t('Tối ưu giá', 'Pricing Optimizer'),
          t(
            'Ước tính khả năng chốt bằng XGBoost để cân đối lợi nhuận và sức cạnh tranh.',
            'Win-rate estimation powered by XGBoost to maximize profit while maintaining competitive win probability.',
          ),
        ],
        [
          t('Bảo vệ biên lợi nhuận', 'Margin Guardrails'),
          t(
            'Kiểm tra ngưỡng lợi nhuận tối thiểu của doanh nghiệp trước khi báo giá.',
            'Corporate margin floor enforcement preventing accidental unprofitable quotations.',
          ),
        ],
        [
          t('Đối soát hóa đơn', 'Invoice Reconciliation'),
          t(
            'So sánh hàng loạt hóa đơn thực tế với dự toán để tìm chênh lệch.',
            'Batch reconcile actual supplier billing against quoted estimates to identify variances.',
          ),
        ],
      ],
    },
    {
      role: t('Quản trị viên', 'Administrator'),
      route: 'admin',
      items: [
        [
          t('Duyệt danh mục', 'Catalog Moderation'),
          t(
            'Xác minh, từ chối hoặc ẩn địa điểm, trải nghiệm và minh chứng của đối tác.',
            'Verify, reject, or hide POIs, experiences, and partner evidence submissions.',
          ),
        ],
        [
          t('Người dùng và phân quyền', '4-Tier RBAC & Users'),
          t(
            'Quản lý tài khoản, bốn vai trò và nhật ký truy cập.',
            'Manage accounts, assign roles (Traveler, Provider, Operator, Admin), and review access logs.',
          ),
        ],
        [
          t('Gộp địa điểm trùng', 'Duplicate POI Merge'),
          t(
            'Tìm bản ghi gần giống rồi hợp nhất hình học và trải nghiệm.',
            'Automated fuzzy-match duplicate detection with one-click geometry and experience merging.',
          ),
        ],
        [
          t('Quản lý tích hợp', 'Encrypted Integrations'),
          t(
            'Bảo vệ thông tin kết nối Goong, Gemini, Google OAuth, VNPay và MoMo bằng Fernet khi lưu.',
            'Manage Goong, Gemini, Google OAuth, VNPay, and MoMo credentials encrypted with Fernet at rest.',
          ),
        ],
        [
          t('Nhập dữ liệu', 'Staging Imports'),
          t(
            'Rà soát, làm sạch rồi đưa địa điểm đã duyệt vào danh mục chính.',
            'Review, clean, and promote batch POI imports into the live production catalog.',
          ),
        ],
        [
          t('Vận hành và kiểm toán', 'Operations & Audit'),
          t(
            'Theo dõi hàng đợi giao dịch, tác vụ nền, sự kiện hệ thống và nhật ký bảo mật.',
            'Monitor transactional outbox, background worker status, system events, and security audit log.',
          ),
        ],
      ],
    },
  ]
  return { ARCH_NODES, ARCH_EDGES, ENTITIES, DECISIONS, REPO_TREE, PLATFORM }
}

const vietnamese = build(true)
const english = build(false)
export const contentFor = (vi: boolean) => (vi ? vietnamese : english)
