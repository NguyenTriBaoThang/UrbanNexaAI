import type { Status } from './site'

export interface RoadItem {
  text: string
  status: Status
  note?: string
}

function build(vi: boolean) {
  const t = (v: string, e: string) => (vi ? v : e)
  /* Demo walkthrough: order and content follow docs/pitch/DEMO_SCRIPT.md (5–7 minute live demo). */
  const DEMO_STEPS = [
    {
      time: '0:00–0:45',
      title: t('Giới thiệu', 'Introduction'),
      action: t('Mở trang chủ.', 'Open the home page.'),
      point: t(
        'Địa điểm vẫn mở cửa nhưng ca trải nghiệm có thể đã kết thúc. Cần kiểm tra thời điểm khách có thể tham gia.',
        'A POI being open does not mean the experience is running when you arrive. Goal: find the right experience at the right time.',
      ),
    },
    {
      time: '0:45–2:00',
      title: t('Bản sao số', 'Digital Twin'),
      action: t(
        'Mở Mô phỏng 3D trong tài liệu, so sánh tuyến đi bộ và xe máy rồi chọn một địa danh.',
        'In the documentation, open 3D simulation, compare the walking and motorbike routes, then inspect a landmark.',
      ),
      point: t(
        'Hai tuyến cùng điểm đầu và cuối có thời gian đi khác nhau. Dùng thanh tiến trình hoặc kéo để xoay cảnh.',
        'The two stored routes have the same endpoints and different travel times. Use the timeline or drag to rotate the scene.',
      ),
    },
    {
      time: '2:00–3:30',
      title: t('Khám phá', 'Explore'),
      action: t(
        'Mở /explore, chọn hoạt động thủ công, chỉnh ngân sách và số người.',
        'Open /explore, pick a craft tag, adjust budget and group size.',
      ),
      point: t(
        'Thẻ trải nghiệm nghiêng khi tương tác. Bản đồ dịch chuyển đến địa điểm đã chọn.',
        'Experience cards with a tilt effect; the map centers on the selected location.',
      ),
    },
    {
      time: '3:30–4:45',
      title: t('Lập lịch', 'Planning'),
      action: t(
        'Mở /planner, chọn ngày mai từ 09:00 đến 16:00, 2 người, 1.200.000 ₫, thích ẩm thực và thủ công.',
        'Open /planner: tomorrow 09:00–16:00, 2 people, 1,200,000 VND, food and craft.',
      ),
      point: t(
        'Bản xem trước cập nhật giờ, chi phí mỗi người và phương tiện khi thông tin thay đổi.',
        'A live preview recomputes hours, per-person cost and transport as the form changes.',
      ),
    },
    {
      time: '4:45–5:45',
      title: t('Lịch trình và lý do', 'Itinerary & reasons'),
      action: t('Tạo lịch rồi mở /itinerary/:id.', 'Generate the itinerary and open /itinerary/:id.'),
      point: t(
        'Xem các chỉ số, thời gian từng chặng, mã lý do và những điểm còn cần xác nhận.',
        'KPI cards, a timeline, travel time between stops, reason codes, and stops flagged tentative when confirmation is needed.',
      ),
    },
    {
      time: '5:45–6:30',
      title: t('Cổng đối tác và điều hành', 'Provider & Operator Portal'),
      action: t('Mở khu vực làm việc của đối tác.', 'Open the partner workspace.'),
      point: t(
        'Đối tác quản lý ca. Điều hành tour lập báo giá và cập nhật đơn giá.',
        'Providers manage slots; tour operators generate quotes and configure rate cards.',
      ),
    },
  ]

  const GALLERY = [
    {
      file: 'home_3d.webp',
      title: t('Sài Gòn 3D', '3D Saigon cityscape'),
      feature: t('Bản sao số', 'Digital Twin'),
      text: t(
        'Cảnh WebGL với công trình, sông, điểm đánh dấu và chế độ ngày đêm.',
        'WebGL city hero with buildings, river and POI pins, plus night and day themes.',
      ),
    },
    {
      file: 'explore.webp',
      title: t('Khám phá', 'Explore'),
      feature: t('Tìm kiếm và bộ lọc', 'Search & filters'),
      text: t(
        'Lọc trải nghiệm theo sở thích, ngân sách, số người và khoảng cách.',
        'Experience cards with filters for intent, budget, group size and distance.',
      ),
    },
    {
      file: 'planner.webp',
      title: t('Các bước lập lịch', 'Planner wizard'),
      feature: t('Lập lịch theo ca', 'Slot-aware planning'),
      text: t('Biểu mẫu ba bước có bản xem trước lịch trong ngày.', 'Three-step form with a live day preview.'),
    },
    {
      file: 'map_3d.webp',
      title: t('Bản đồ vectơ 3D', '3D vector map'),
      feature: t('Bản sao số', 'Digital Twin'),
      text: t('Các điểm đánh dấu có hiệu ứng lan tỏa.', 'Map view with radar-style pins.'),
    },
    {
      file: 'provider.webp',
      title: t('Khu vực đối tác', 'Provider workspace'),
      feature: t('Cổng đối tác', 'Provider portal'),
      text: t(
        'Quản lý ca và đơn đặt chỗ của đối tác địa phương.',
        'Slot and booking management for local partners.',
      ),
    },
  ]

  /* Project story: from docs/pitch/COMPETITION_SUBMISSION.md. */
  const STORY = [
    {
      label: t('Vấn đề', 'Problem'),
      text: t(
        'Giờ mở cửa trên bản đồ chưa cho biết lớp làm gốm hay nấu ăn còn chỗ. Khi khách đến, ca có thể đã đầy hoặc kết thúc.',
        'Map apps show static places and generic opening hours. A pottery workshop or cooking class does not run all day, so visitors arrive to a closed session or a full class.',
      ),
    },
    {
      label: t('Hạn chế', 'Existing limitation'),
      text: t(
        'Lịch do trợ lý hội thoại đề xuất có thể chứa địa chỉ, thời gian và mức giá chưa kiểm chứng.',
        'Using a general chatbot for itineraries tends to produce unverifiable plans: invented addresses, wrong travel times and inaccurate prices.',
      ),
    },
    {
      label: t('Cách tiếp cận', 'Approach'),
      text: t(
        'Tách địa điểm, trải nghiệm và ca. Dùng bộ lập lịch kiểm tra tính khả thi và chỉ sử dụng kết quả AI đã được kiểm tra.',
        'Separate place, activity and session (POI, Experience, Slot). Let a deterministic planner own feasibility, and use language and ML models only where they are checked.',
      ),
    },
    {
      label: t('Giải pháp kỹ thuật', 'Technical innovation'),
      text: t(
        'Lập lịch theo ca, kiểm tra cấu trúc đầu ra, tìm kiếm E5 cục bộ, thử nghiệm XGBoost, điều chỉnh lịch theo sự kiện, tối ưu báo giá và ghi rõ tình trạng dữ liệu.',
        'Slot-aware planning, schema-validated LLM output, local E5 retrieval, an XGBoost tie-break ranker, event-driven replanning, B2B tour pricing optimizer, and explicit data status labels.',
      ),
    },
    {
      label: t('Lợi ích', 'User impact'),
      text: t(
        'Du khách có lịch phù hợp với thời gian và ngân sách. Đối tác công bố sức chứa. Đơn vị lữ hành kiểm soát lợi nhuận khi báo giá.',
        'Travelers get plans that respect time and budget; local providers publish real capacity; tour operators generate margin-protected quotes.',
      ),
    },
  ]

  /* Full project roadmap (Phase 0–15); audited against actual codebase. */
  const ROADMAP: RoadItem[] = [
    {
      text: t(
        'Kiến trúc nền, lược đồ PostGIS và dữ liệu mẫu',
        'Phase 0: foundation architecture, PostGIS schema, sample data',
      ),
      status: 'implemented',
    },
    {
      text: t('Giao diện khám phá, bộ lọc và bản đồ Leaflet', 'Phase 1: explore UI, search filters, Leaflet map'),
      status: 'implemented',
    },
    {
      text: t('Bộ lập lịch theo quy tắc và trục thời gian', 'Phase 2: heuristic planner and itinerary timeline'),
      status: 'implemented',
    },
    {
      text: t(
        'Thành phố Three.js, thẻ nghiêng, bản đồ tương tác và chế độ ngoại tuyến',
        'Phase 2.5: Three.js 3D city, tilt cards, interactive map, offline fallback engine',
      ),
      status: 'implemented',
    },
    {
      text: t('Tìm kiếm ngữ nghĩa đa ngôn ngữ E5 cục bộ', 'Phase 3: local multilingual E5 semantic search'),
      status: 'implemented',
      note: t(
        'Tải trọng số bằng scripts/download_e5_model.py.',
        'Weights downloadable via scripts/download_e5_model.py.',
      ),
    },
    {
      text: t(
        'Điều chỉnh lịch, quản lý và khôi phục phiên bản',
        'Phase 4: dynamic replanning and itinerary versioning & rollback',
      ),
      status: 'implemented',
      note: t(
        'Khôi phục qua POST /api/trips/{id}/restore/{version}.',
        'Rollback verified at POST /api/trips/{id}/restore/{version}.',
      ),
    },
    {
      text: t(
        'Cổng đối tác và trợ lý quản lý ca có xác nhận hai bước',
        'Phase 5: provider portal and signed two-step slot assistant',
      ),
      status: 'implemented',
    },
    {
      text: t('Xếp hạng theo quy tắc và thử nghiệm XGBoost', 'Phase 6: candidate ranker (baseline & XGBoost)'),
      status: 'implemented',
      note: t(
        'Mặc định dùng rule-baseline-v1. Thử XGBoost cần ALLOW_UNVERIFIED_RANKER=true.',
        'rule-baseline-v1 active default; XGBoost pilot requires ALLOW_UNVERIFIED_RANKER=true.',
      ),
    },
    {
      text: t(
        'Rủi ro ngập, thời tiết và chất lượng không khí',
        'Phase 7: flood-risk model and weather/AQI advisory',
      ),
      status: 'implemented',
      note: t(
        'Đã có tư vấn thời tiết. Mô hình ngập đang nghiên cứu ngoại tuyến.',
        'Advisory active; flood model is an offline research prototype.',
      ),
    },
    {
      text: t(
        'Quản trị, kiểm duyệt, gộp bản ghi trùng và nhật ký',
        'Phase 8: admin portal, moderation, duplicate merge, audit logs',
      ),
      status: 'implemented',
    },
    {
      text: t(
        'Trợ lý AI, nhận lịch theo luồng và so sánh phương án',
        'Phase 9: AI Concierge chat, streaming trips, compare view',
      ),
      status: 'implemented',
    },
    {
      text: t(
        'Định tuyến Goong, giữ chỗ, VNPay, MoMo, mã hóa, hàng đợi giao dịch và song ngữ',
        'Phase 10: Goong routing, seat holds, VNPay and MoMo, encrypted integrations, outbox, VI/EN',
      ),
      status: 'implemented',
    },
    {
      text: t(
        'Cảm biến ngập, vé ngoại tuyến và trợ lý giọng nói',
        'Phase 11: IoT flood sensor data, PWA with offline tickets, voice concierge',
      ),
      status: 'planned',
      note: t('Đang nghiên cứu.', 'Active research track.'),
    },
    {
      text: t('Tối ưu báo giá tour doanh nghiệp', 'Phase 12: B2B Tour Operator Quoting & Pricing Optimizer'),
      status: 'implemented',
      note: t(
        'Bảng giá, tổng chi phí, khả năng chốt và bảo vệ lợi nhuận.',
        'Rate cards, cost rollups, win-rate model, and margin protection guard.',
      ),
    },
    {
      text: t(
        'Bộ 20 câu lệnh chuyên biệt phiên bản 3.2.0',
        'Phase 13: Prompt Catalog v3.2.0 (20 specialized workflows)',
      ),
      status: 'implemented',
      note: t(
        'Kiểm tra đầu ra bằng Pydantic và dùng quy tắc dự phòng.',
        'Strict Pydantic structured output validation with heuristic fallback.',
      ),
    },
    {
      text: t(
        'Cổng đối tác và điều hành theo tổ chức (apps/portal)',
        'Phase 14: Partner & Operator Multi-Tenant Portal (apps/portal)',
      ),
      status: 'implemented',
      note: t(
        'React 19 và Tailwind cho đối tác, điều hành và quản trị viên.',
        'React 19 + Tailwind workspace for providers, tour operators, and admins.',
      ),
    },
    {
      text: t(
        'Tạo mô hình Meshy và câu chuyện địa danh',
        'Phase 15: Meshy 3D generative model worker & landmark stories',
      ),
      status: 'implemented',
      note: t(
        'Theo dõi tác vụ nền, lưu GLB và phát thuyết minh.',
        'Background task polling, GLB caching, and audio narration streaming.',
      ),
    },
  ]

  /* Planning pipeline. Steps map to the real code paths. */
  const PIPELINE = [
    {
      id: 'intent',
      title: t('Nhu cầu du khách', 'User intent'),
      where: 'Chat or planner form',
      text: t(
        'Đọc tin nhắn hoặc biểu mẫu để lấy khung giờ, số người, ngân sách, phương tiện và mức độ ưu tiên từng sở thích.',
        'A free-text message or a form produces a window, group size, budget, travel mode and intent weights.',
      ),
    },
    {
      id: 'extract',
      title: t('Tách ràng buộc', 'Constraint extraction'),
      where: 'CONVERSATION_PARSER, chat.py',
      text: t(
        'Mô hình ngôn ngữ hoặc quy tắc cục bộ tạo dữ liệu có cấu trúc. Hệ thống loại bỏ kết quả sai định dạng.',
        'An LLM (or the local fallback) fills a structured constraints object. Output is schema-validated; invalid output is rejected.',
      ),
    },
    {
      id: 'retrieve',
      title: t('Tìm ứng viên', 'Candidate retrieval'),
      where: 'catalog.py, experience_service.py',
      text: t(
        'Đọc trải nghiệm và ca từ PostgreSQL. Thu hẹp danh sách bằng từ khóa hoặc độ tương đồng ngữ nghĩa E5.',
        'Experiences and their slots are read from PostgreSQL. Keyword search or E5 semantic ranking can narrow the set.',
      ),
    },
    {
      id: 'feasible',
      title: t('Kiểm tra điều kiện', 'Availability validation'),
      where: 'planner_service.py, availability_service.py',
      text: t(
        'Giữ điểm đã khóa, loại ca vượt ngân sách, ngoài khung giờ hoặc khiến khách về muộn. Nếu chưa có số chỗ, lịch cần xác nhận.',
        'Candidates that exceed the remaining budget, fall outside the window or cannot finish before the return deadline are skipped; locked experiences are preserved. If a slot’s capacity is not reported, the plan is marked tentative.',
      ),
    },
    {
      id: 'travel',
      title: t('Thời gian di chuyển', 'Travel time'),
      where: 'routing_service.py',
      text: t(
        'Lấy khoảng cách, thời gian và hình học từng chặng. Mỗi ước tính có nguồn, thời điểm tính và hạn hiệu lực.',
        'Distance, duration and geometry per leg from the configured router (mock in tests). ETAs carry a source, calculation time, and an expiry.',
      ),
    },
    {
      id: 'rank',
      title: t('Phân thứ tự', 'Tie-break ranking'),
      where: 'ml_ranker_service.py',
      text: t(
        'Khi nhiều ứng viên cùng đáp ứng ca sớm nhất, dùng điểm phù hợp để chọn. Mặc định dùng rule-baseline-v1, có thể thử XGBoost.',
        'Among candidates at the earliest feasible time, candidate fit scores order ties (rule-baseline-v1 active default; XGBoost pilot when enabled).',
      ),
    },
    {
      id: 'build',
      title: t('Ghép lịch', 'Itinerary construction'),
      where: 'planner_engine.py, planner_service.py',
      text: t(
        'Xếp ca khả thi sớm nhất ở mỗi bước. Tính cả chặng cuối khi kiểm tra hạn trở về.',
        'At each step the earliest feasible slot is scheduled; the return deadline is checked including the last leg.',
      ),
    },
    {
      id: 'final',
      title: t('Kết quả', 'Final itinerary'),
      where: 'PlanResponse',
      text: t(
        'Xem điểm dừng, tuyến, trạng thái khả thi hay cần xác nhận, mã lý do và dữ liệu còn thiếu.',
        'Stops, routes, a feasibility status (feasible or tentative), reason codes and uncertainty notes.',
      ),
    },
  ]

  /* Illustrative demo data for the client-side concierge demo. */
  const CHAT_EXAMPLES = [
    {
      id: 'afternoon',
      label: t('Chiều khám phá văn hóa', 'Afternoon of culture'),
      prompt: t(
        'Tôi có một buổi chiều ở Sài Gòn, thích văn hóa và cà phê, ngân sách khoảng 800k.',
        'I have an afternoon in Saigon and like culture and coffee. My budget is about 800,000 VND.',
      ),
      reply: t(
        'Mình ghi nhận: khoảng 4 giờ, ngân sách 800.000đ, ưu tiên văn hóa và cà phê. Bạn đi mấy người, và bằng phương tiện gì?',
        'I have noted about four hours, a budget of 800,000 VND, culture and coffee. How many people are going, and how will you travel?',
      ),
      constraints: [
        [t('Thời lượng', 'Duration'), t('4 giờ', '4h')],
        [t('Ngân sách', 'Budget'), t('800.000 ₫', '800,000 VND')],
        [t('Khu vực', 'Location'), t('Quận 1', 'District 1')],
        [t('Sở thích', 'Interest'), t('Văn hóa', 'Culture')],
        [t('Sở thích', 'Interest'), t('Cà phê', 'Coffee')],
        [t('Còn thiếu', 'Missing'), t('Số người, phương tiện', 'Group size, transport')],
      ],
    },
    {
      id: 'craft',
      label: t('Hai người làm thủ công', 'Craft day, two people'),
      prompt: t(
        'Nhóm mình 2 người, đi từ 08:30 đến 16:30, thích làm gốm và ẩm thực, ngân sách 1 triệu bằng xe máy.',
        'Two of us are going by motorbike from 08:30 to 16:30. We like pottery and food and have a budget of one million VND.',
      ),
      reply: t(
        'Đã đủ thông tin cơ bản. Mình sẽ tìm các ca còn chỗ trong khung 08:30–16:30 và ghép lịch trình.',
        'I’ll look for sessions with space between 08:30 and 16:30 and build your itinerary.',
      ),
      constraints: [
        [t('Khung giờ', 'Window'), '08:30 – 16:30'],
        [t('Quy mô', 'Group'), t('2 người', '2 people')],
        [t('Ngân sách', 'Budget'), t('1.000.000 ₫', '1,000,000 VND')],
        [t('Phương tiện', 'Transport'), t('Xe máy', 'Motorcycle')],
        [t('Sở thích', 'Interest'), t('Thủ công', 'Craft')],
        [t('Sở thích', 'Interest'), t('Ẩm thực', 'Food')],
      ],
    },
    {
      id: 'rain',
      label: t('Ngày mưa, ở trong nhà', 'Rainy day, indoor'),
      prompt: t(
        'Hôm nay trời mưa, mình đi 3 người, 6 tiếng ở Quận 1, muốn hoạt động trong nhà, tầm 1 triệu.',
        'It’s raining today. Three of us have six hours in District 1. We want indoor activities for about one million VND.',
      ),
      reply: t(
        'Mình sẽ ưu tiên hoạt động trong nhà. Bạn muốn xuất phát lúc mấy giờ?',
        'I’ll prioritize indoor activities. What time would you like to start?',
      ),
      constraints: [
        [t('Thời lượng', 'Duration'), t('6 giờ', '6h')],
        [t('Quy mô', 'Group'), t('3 người', '3 people')],
        [t('Ngân sách', 'Budget'), t('1.000.000 ₫', '1,000,000 VND')],
        [t('Khu vực', 'Location'), t('Quận 1', 'District 1')],
        [t('Ưu tiên', 'Preference'), t('Trong nhà', 'Indoor')],
        [t('Còn thiếu', 'Missing'), t('Giờ bắt đầu', 'Start time')],
      ],
    },
  ]

  /* Replanning demo: illustrative sample data, not backend output. */
  const REPLAN_BEFORE = [
    {
      time: '09:00',
      name: t('Thử cà phê', 'Coffee tasting'),
      kind: t('Cà phê', 'Coffee'),
      slot: t('Ca A · Còn 6/10 chỗ', 'Slot A · 6/10 left'),
    },
    {
      time: '10:30',
      name: t('Bảo tàng thành phố', 'City museum'),
      kind: t('Bảo tàng', 'Museum'),
      slot: t('Ca B · Đang mở', 'Slot B · open'),
    },
    {
      time: '13:00',
      name: t('Lớp sơn mài', 'Lacquer workshop'),
      kind: t('Xưởng thủ công', 'Local workshop'),
      slot: t('Ca C · Còn 3/8 chỗ', 'Slot C · 3/8 left'),
    },
    {
      time: '15:00',
      name: t('Dạo bờ sông', 'Riverside walk'),
      kind: t('Ven sông', 'Riverside'),
      slot: t('Ca D · Đang mở', 'Slot D · open'),
    },
  ]
  const REPLAN_AFTER = {
    time: '13:00',
    name: t('Xưởng gốm', 'Ceramics studio'),
    kind: t('Trải nghiệm thay thế', 'Alternative experience'),
    slot: t('Ca E · Còn 4/6 chỗ', 'Slot E · 4/6 left'),
  }

  /* Candidate ranker features (15 features in ranker-features-v2). */
  const FEATURES: [string, string][] = [
    [
      'tag_jaccard',
      t(
        'Chỉ số Jaccard giữa nhãn sở thích và nhãn trải nghiệm',
        'Jaccard similarity between user intent tags and experience tags',
      ),
    ],
    ['intent_match', t('Mức độ khớp với nhu cầu chính', 'Direct match score against primary user intent')],
    ['is_hands_on', t('Hoạt động có phần thực hành', 'Whether the activity is hands-on / workshop')],
    ['is_indoor', t('Hoạt động diễn ra trong nhà', 'Whether the activity takes place indoors')],
    [
      'duration_ratio',
      t(
        'Thời lượng trải nghiệm so với khung giờ còn trống',
        'Experience duration relative to available time window',
      ),
    ],
    [
      'eta_ratio',
      t('Thời gian đi so với thời lượng trải nghiệm', 'Travel duration relative to experience duration'),
    ],
    ['total_time_ratio', t('Tỷ lệ thời gian còn lại cần dùng', 'Share of remaining schedule window consumed')],
    [
      'group_cost_ratio',
      t('Chi phí cả nhóm so với ngân sách còn lại', 'Total group cost relative to remaining budget'),
    ],
    ['rain_mm', t('Lượng mưa dự báo vào giờ ghé', 'Predicted precipitation at scheduled stop time')],
    [
      'outdoor_rain_mm',
      t(
        'Mức trừ điểm do mưa cho hoạt động ngoài trời',
        'Rainfall penalty applied specifically to outdoor activities',
      ),
    ],
    ['temperature_c', t('Nhiệt độ khi ghé (°C)', 'Ambient temperature (°C) at scheduled stop time')],
    ['pm2_5', t('Nồng độ PM2.5 dự báo', 'Predicted PM2.5 air pollution level')],
    ['european_aqi', t('Chỉ số chất lượng không khí châu Âu', 'European Air Quality Index rating')],
    [
      'is_hands_on_known',
      t(
        'Đã xác minh hoạt động có thực hành hay chưa',
        'Flag indicating whether hands-on attribute is verified (prevents missing-data skew)',
      ),
    ],
    [
      'is_indoor_known',
      t(
        'Đã xác minh hoạt động trong nhà hay chưa',
        'Flag indicating whether indoor attribute is verified (prevents missing-data skew)',
      ),
    ],
  ]

  /* B2B Quote Win Model features (18 features in quote-win-features-v1). */
  const QUOTE_WIN_FEATURES: [string, string][] = [
    ['pax', t('Số khách trong đoàn', 'Number of guests in the tour group')],
    ['days', t('Số ngày của chuyến đi', 'Total duration of the tour in days')],
    ['lead_days', t('Khoảng thời gian từ lúc đặt đến ngày đi', 'Advance booking notice before tour departure')],
    [
      'seg_family / corporate / school',
      t('Phân khúc khách hàng mã hóa theo từng nhóm', 'Target client customer segment one-hot flags'),
    ],
    [
      'dest_cu_chi / mekong / can_gio / vung_tau / city',
      t('Khu vực điểm đến mã hóa theo từng nhóm', 'Destination region category one-hot flags'),
    ],
    [
      'weekend',
      t('Lịch có trùng thứ Bảy hoặc Chủ nhật', 'Flag indicating whether tour dates overlap Saturday/Sunday'),
    ],
    ['holiday', t('Lịch có trùng ngày lễ ở Việt Nam', 'Flag indicating Vietnamese national public holidays')],
    ['tet', t('Lịch có trùng cao điểm Tết Nguyên đán', 'Flag indicating Lunar New Year peak holiday window')],
    ['month', t('Tháng khởi hành (1–12)', 'Calendar month of tour departure (1–12)')],
    [
      'competitor_price_index',
      t(
        'Chỉ số giá đối thủ đã chuẩn hóa lúc báo giá',
        'Normalized competitor market price index at quotation time',
      ),
    ],
    [
      'rain_prob',
      t(
        'Xác suất mưa theo lịch sử hoặc dự báo trong thời gian đi',
        'Historical / forecast probability of rain during tour window',
      ),
    ],
    [
      'response_time_h',
      t(
        'Số giờ từ lúc khách hỏi đến khi gửi báo giá',
        'Hours elapsed between client inquiry and operator quote dispatch',
      ),
    ],
    ['cost_per_pax', t('Chi phí nhà cung cấp trên mỗi khách (VND)', 'Base supplier cost per guest in VND')],
    [
      'price_ratio_cost',
      t(
        'Tỷ lệ giá chào trên chi phí mỗi khách, có ràng buộc đơn điệu giảm',
        'Quoted price divided by cost per guest (monotone negative constraint)',
      ),
    ],
    [
      'price_ratio_comp',
      t(
        'Giá chào so với chỉ số giá đối thủ, có ràng buộc đơn điệu giảm',
        'Quoted price relative to competitor price index (monotone negative constraint)',
      ),
    ],
  ]

  /* Prompt Catalog v3.2.0: 20 specialized workflows. */
  const PROMPTS = [
    [
      'CONVERSATION_PARSER',
      t(
        'Trích xuất thời gian, ngân sách, số người và sở thích từ hội thoại',
        'Extract structured trip constraints from free-form chat (time, budget, group, intents)',
      ),
    ],
    [
      'EXPERIENCE_TAGGER',
      t(
        'Phân loại, gắn nhãn thực hành, trong nhà, ngoài trời và chủ đề',
        'Categorize and tag experiences (hands-on, indoor/outdoor, thematic intents)',
      ),
    ],
    [
      'INTENT_SIMILARITY',
      t(
        'Tính độ tương đồng ngữ nghĩa và chủ đề giữa hai trải nghiệm',
        'Compute semantic affinity and topical similarity between two experiences',
      ),
    ],
    [
      'REPLAN_ADVISOR',
      t(
        'Đề xuất và giải thích phương án thay thế đã qua bộ lọc',
        'Recommend and justify optimal replacements from solver-filtered candidate pools',
      ),
    ],
    [
      'XAI_EXPLANATION',
      t(
        'Giải thích gợi ý của thuật toán bằng tiếng Việt',
        'Generate natural-language explanations in Vietnamese for algorithmic recommendations',
      ),
    ],
    [
      'PROVIDER_ASSISTANT',
      t(
        'Xử lý yêu cầu quản lý ca bằng lời nhắn có xác nhận hai bước',
        'Process natural-language slot management requests with two-step cryptographic tokens',
      ),
    ],
    [
      'FEEDBACK_LABELER',
      t(
        'Chấm chất lượng phản hồi theo thang 0–3 để tạo dữ liệu học máy',
        'Grade traveler feedback and ratings on a standardized 0–3 quality rubric for ML data',
      ),
    ],
    [
      'WEATHER_AQI_ADVISOR',
      t(
        'Đánh giá mưa, nóng và bụi mịn PM2.5 tại các điểm ngoài trời',
        'Evaluate rain, heat, and PM2.5 air pollution hazards for outdoor itinerary stops',
      ),
    ],
    [
      'CHAT_INTENT_ROUTER',
      t(
        'Phân loại ý định khám phá, lập lịch, chỉnh sửa hoặc hỗ trợ',
        'Classify conversational turns into discovery, planning, modification, or support intents',
      ),
    ],
    [
      'TRAVEL_ASSISTANT',
      t(
        'Cung cấp thông tin văn hóa và chỉ dẫn tại địa phương',
        'Interactive conversational local concierge providing cultural and navigational context',
      ),
    ],
    [
      'TRIP_PARSER',
      t(
        'Đọc yêu cầu phức tạp của hành trình nhiều ngày',
        'Extract multi-day complex itinerary preferences from unstructured travel briefs',
      ),
    ],
    [
      'TRIP_PLANNER',
      t(
        'Soạn đề cương mô tả hành trình',
        'Draft comprehensive narrative itinerary outlines for travel planning workflows',
      ),
    ],
    [
      'TRIP_FOLLOWUP',
      t(
        'Đặt câu hỏi khi thiếu ràng buộc cần thiết',
        'Generate targeted clarification questions when essential constraints are missing',
      ),
    ],
    [
      'TRIP_GROUP_REVIEW',
      t(
        'Tổng hợp và dung hòa sở thích khác nhau của các thành viên',
        'Synthesize and reconcile conflicting preferences from multi-traveler groups',
      ),
    ],
    [
      'ITINERARY_RANKER',
      t(
        'Xếp hạng lại chuỗi điểm theo ngữ nghĩa và ngữ cảnh',
        'Perform semantic and contextual re-ranking across candidate trip sequences',
      ),
    ],
    [
      'RATE_CARD_EXTRACTOR',
      t(
        'Trích bảng giá và bậc giá từ hợp đồng nhà cung cấp',
        'Extract structured service rate cards and tier pricing from partner contracts',
      ),
    ],
    [
      'INVOICE_EXTRACTOR',
      t(
        'Đọc các dòng hóa đơn và tổng tiền để đối soát',
        'Parse line items and totals from supplier invoices for automated billing reconciliation',
      ),
    ],
    [
      'QUOTE_REQUEST_PARSER',
      t(
        'Chuyển yêu cầu báo giá và thông tin đoàn thành dữ liệu có cấu trúc',
        'Parse corporate RFP requirements and group parameters into structured quote models',
      ),
    ],
    [
      'QUOTE_EXPLAINER',
      t(
        'Soạn đề xuất báo giá nêu rõ lợi ích cho khách',
        'Draft polished, value-oriented quotation proposals for prospective clients',
      ),
    ],
    [
      'MARGIN_RESCUE_EXPLAINER',
      t(
        'Giải thích và đề xuất phương án khi giá yêu cầu thấp hơn ngưỡng lợi nhuận',
        'Provide business rationales and alternatives when a requested price breaches the margin floor',
      ),
    ],
  ]

  /* Digital twin: schematic coordinates in a 0–1000 × 0–600 space. Illustrative, not surveyed. */
  const TWIN_POIS = [
    {
      id: 'p1',
      name: t('Nhà thờ Đức Bà', 'Notre-Dame Cathedral'),
      kind: t('Địa danh', 'Landmark'),
      x: 360,
      y: 200,
      note: t(
        'Có mô hình GLB trong trình xem 3D của ứng dụng.',
        'Landmark that has a GLB model in the product’s 3D viewer.',
      ),
    },
    {
      id: 'p2',
      name: t('Khu Bến Thành', 'Ben Thanh area'),
      kind: t('Chợ', 'Market'),
      x: 430,
      y: 300,
      note: t('Tập trung nhiều quán ăn và cà phê.', 'Dense food and coffee cluster.'),
    },
    {
      id: 'p3',
      name: t('Đường ven sông', 'Riverside promenade'),
      kind: t('Ven sông', 'Riverside'),
      x: 640,
      y: 330,
      note: t('Hoạt động ngoài trời, phụ thuộc thời tiết.', 'Outdoor; sensitive to rain.'),
    },
    {
      id: 'p4',
      name: t('Xưởng thủ công', 'Craft studio'),
      kind: t('Xưởng', 'Workshop'),
      x: 250,
      y: 360,
      note: t('Thực hành trong nhà theo ca.', 'Hands-on, indoor, slot-based.'),
    },
    {
      id: 'p5',
      name: t('Bảo tàng thành phố', 'City museum'),
      kind: t('Bảo tàng', 'Museum'),
      x: 520,
      y: 150,
      note: t('Trong nhà, giờ hoạt động khác với giờ tổ chức ca.', 'Indoor; opening hours and slots differ.'),
    },
  ]
  const TWIN_EXPERIENCES = [
    {
      id: 'e1',
      poi: 'p4',
      name: t('Lớp làm gốm', 'Pottery session'),
      x: 288,
      y: 336,
      note: t('Tổ chức tại xưởng thủ công.', 'Experience hosted at the craft studio.'),
    },
    {
      id: 'e2',
      poi: 'p2',
      name: t('Thử cà phê', 'Coffee tasting'),
      x: 472,
      y: 280,
      note: t('Tổ chức gần chợ Bến Thành.', 'Experience hosted near Ben Thanh.'),
    },
    {
      id: 'e3',
      poi: 'p5',
      name: t('Tham quan có hướng dẫn', 'Guided tour'),
      x: 566,
      y: 126,
      note: t('Tổ chức tại bảo tàng.', 'Experience hosted at the museum.'),
    },
  ]
  return {
    DEMO_STEPS,
    GALLERY,
    STORY,
    ROADMAP,
    PIPELINE,
    CHAT_EXAMPLES,
    REPLAN_BEFORE,
    REPLAN_AFTER,
    FEATURES,
    QUOTE_WIN_FEATURES,
    PROMPTS,
    TWIN_POIS,
    TWIN_EXPERIENCES,
  }
}

const vietnamese = build(true)
const english = build(false)
export const examplesFor = (vi: boolean) => (vi ? vietnamese : english)
