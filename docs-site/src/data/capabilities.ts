import { SRC, type Status } from './site'

export interface Capability {
  title: string
  status: Status
  body: string
  evidence: string
  caveat?: string
}

function build(vi: boolean) {
  const t = (v: string, e: string) => (vi ? v : e)
  const CAPABILITIES: Capability[] = [
    {
      title: t('Địa điểm → Trải nghiệm → Ca', 'POI → Experience → Slot model'),
      status: 'verified',
      body: t(
        'Mỗi địa điểm có thể tổ chức nhiều hoạt động. Từng hoạt động có các ca giới hạn thời gian và sức chứa. Điểm dừng có lịch hẹn tham chiếu đúng ca.',
        'Places, the activities hosted there, and the time-boxed, capacity-limited sessions of each activity are separate entities. Itinerary stops reference a slot, not just a place.',
      ),
      evidence: SRC.entities,
    },
    {
      title: t('Lập lịch theo ca', 'Slot-aware deterministic planner'),
      status: 'verified',
      body: t(
        'Bộ lập lịch chọn ca sớm nhất khả thi sau khi kiểm tra ngân sách, thời gian đi và về, giờ mở cửa, số chỗ và các điểm đã khóa.',
        'A deterministic scheduler filters infeasible candidates and schedules the earliest feasible slot. Hard constraints (budget, time window, return deadline, opening hours, capacity, locked stops) are strictly enforced.',
      ),
      evidence: SRC.planner,
    },
    {
      title: t('Báo giá tour doanh nghiệp', 'B2B Tour Operator Quoting & Pricing'),
      status: 'verified',
      body: t(
        'Dùng bảng giá nhà cung cấp để cộng chi phí, tối ưu biên lợi nhuận và đối soát hóa đơn sau tour.',
        'Generates professional tour quotations for corporate & agency clients with rate-card integration, cost rollups, automated profit margin optimization, and post-tour invoice reconciliation.',
      ),
      evidence: SRC.quote,
    },
    {
      title: t('Bảo vệ biên lợi nhuận', 'Margin Protection Guardrail'),
      status: 'verified',
      body: t(
        'Kiểm tra ngưỡng lợi nhuận của doanh nghiệp và tính mức giá tối thiểu đáp ứng ngưỡng đó.',
        'Strict margin guardrail prevents tour quotes from breaching corporate floor percentages. Automatically computes the minimal price restoring margin feasibility.',
      ),
      evidence: 'apps/api/app/services/quote/margin_guard.py',
    },
    {
      title: t('Trợ lý AI phiên bản 3.2.0', 'AI Concierge (Catalog v3.2.0)'),
      status: 'verified',
      body: t(
        'Trích xuất yêu cầu chuyến đi từ hội thoại tiếng Việt và tiếng Anh với 20 quy trình chuyên biệt. Khi chưa cấu hình mô hình, hệ thống có thể dùng quy tắc cục bộ.',
        'Extracts structured trip constraints from free-form Vietnamese and English chat across 20 specialized workflows. With no LLM configured, it responds via a deterministic local heuristic fallback.',
      ),
      evidence: 'apps/api/app/api/routes/chat.py',
      caveat: t(
        'Chế độ mô hình ngôn ngữ cần khóa API tương thích OpenAI.',
        'LLM mode requires an OpenAI-compatible API key; local fallback provides deterministic heuristic extraction.',
      ),
    },
    {
      title: t('Tìm kiếm ngữ nghĩa E5', 'Semantic search (Multilingual E5)'),
      status: 'partial',
      body: t(
        'GET /api/experience-search?semantic=true dùng multilingual-e5-base để mã hóa câu hỏi và mô tả ngay trên CPU.',
        'GET /api/experience-search?semantic=true embeds queries and descriptions locally on CPU using multilingual-e5-base without external network calls.',
      ),
      evidence: SRC.e5,
      caveat: t(
        'Tải trọng số bằng scripts/download_e5_model.py. Nếu thiếu trọng số, hệ thống tìm theo từ khóa.',
        'Model weights are downloadable via scripts/download_e5_model.py; offline fallback performs fast keyword matching.',
      ),
    },
    {
      title: t('Thử nghiệm xếp hạng XGBoost', 'XGBoost ranking (Experimental pilot)'),
      status: 'experimental',
      body: t(
        'Dùng 15 đặc trưng trong ranker-features-v2 để phân thứ tự. Dữ liệu huấn luyện có nhãn tổng hợp nên cần ALLOW_UNVERIFIED_RANKER=true để thử mô hình.',
        '15 deterministic features (ranker-features-v2) score candidate fit to break ties. Production defaults to rule-baseline-v1; XGBoost pilot requires ALLOW_UNVERIFIED_RANKER=true due to weak synthetic labels.',
      ),
      evidence: SRC.ranker,
      caveat: t(
        'Mặc định dùng rule-baseline-v1.',
        'Default production model is rule-baseline-v1; XGBoost model is quarantined as an experimental pilot.',
      ),
    },
    {
      title: t('Điều chỉnh lịch khi có thay đổi', 'Dynamic replanning'),
      status: 'verified',
      body: t(
        'Khi gặp SLOT_CANCELLED hoặc WEATHER_ALERT, bộ lập lịch lọc phương án trước khi REPLAN_ADVISOR đề xuất. Phương án được chấp nhận sẽ tạo phiên bản mới.',
        'Reacts to SLOT_CANCELLED or WEATHER_ALERT events. Solver-filtered candidates pass to the REPLAN_ADVISOR prompt; accepted proposals generate a new immutable itinerary version.',
      ),
      evidence: SRC.replan,
    },
    {
      title: t('Phiên bản và khôi phục', 'Itinerary versioning & Rollback'),
      status: 'verified',
      body: t(
        'Xem và so sánh các bản lưu của lịch trình. Khôi phục trong một giao dịch qua POST /api/trips/{id}/restore/{version}.',
        'Itineraries maintain immutable version snapshots. Clients can list versions, inspect side-by-side diffs, and perform atomic rollback via POST /api/trips/{id}/restore/{version}.',
      ),
      evidence: 'apps/api/app/api/routes/trips.py',
    },
    {
      title: t('Mô hình rủi ro ngập', 'Flood risk model'),
      status: 'experimental',
      body: t(
        'POST /api/ml/flood-risk dự báo cho từng đoạn đường dựa trên báo cáo ngập trước đây. Nếu thiếu quan sát, kết quả là unknown.',
        'POST /api/ml/flood-risk serves batch segment predictions from historical flood reports. Missing sensor observations return unknown rather than assuming safe conditions.',
      ),
      evidence: SRC.flood,
      caveat: t(
        'Nguyên mẫu nghiên cứu ngoại tuyến, chưa kết nối với đồ thị định tuyến đang hoạt động.',
        'Offline research prototype; not currently integrated into active road routing graph.',
      ),
    },
    {
      title: t('Thời tiết và chất lượng không khí', 'Weather and AQI advisory'),
      status: 'verified',
      body: t(
        'WEATHER_AQI_ADVISOR phân tích lượng mưa, nhiệt độ và PM2.5 để cân nhắc đổi hoạt động ngoài trời sang trong nhà.',
        'The WEATHER_AQI_ADVISOR prompt analyzes live rainfall, temperature, and PM2.5 levels to proactively recommend indoor switches for outdoor itinerary legs.',
      ),
      evidence: 'apps/api/app/api/routes/ai.py',
    },
    {
      title: t('Đặt chỗ và thanh toán', 'Bookings and payments'),
      status: 'verified',
      body: t(
        'Khóa từng dòng khi giữ chỗ, tự hết hạn và cho phép đối tác duyệt hoặc từ chối. Tích hợp môi trường thử nghiệm VNPay, MoMo và hàng đợi thư giao dịch.',
        'Row-locked seat holds with automatic expiration, provider accept/reject lifecycle, VNPay & MoMo sandbox integrations, and a transactional email outbox.',
      ),
      evidence: 'apps/api/app/api/routes/bookings.py',
    },
    {
      title: t('Cổng đối tác và điều hành', 'Partner & Operator Portal'),
      status: 'verified',
      body: t(
        'Ứng dụng React 19 tách dữ liệu theo tổ chức. Đối tác và điều hành tour cập nhật ca, bảng giá, báo giá và đối soát.',
        'Dedicated multi-tenant React 19 application for Experience Providers and B2B Tour Operators to manage rate cards, draft quotes, update slots, and track reconciliation.',
      ),
      evidence: SRC.portal,
    },
    {
      title: t('Quản trị và phân quyền', 'Admin portal & 4-Tier RBAC'),
      status: 'verified',
      body: t(
        'Quản lý bốn vai trò, xác minh địa điểm, gộp bản ghi trùng, bảo vệ thông tin tích hợp và theo dõi nhật ký.',
        'Fine-grained RBAC enforcing traveler, provider, operator, and admin roles. Includes POI verification, duplicate merge, encrypted integrations, and audit trail.',
      ),
      evidence: 'apps/api/app/api/routes/admin.py',
    },
    {
      title: t('Bản sao số 3D và Meshy', '3D Digital Twin & Generative Meshy'),
      status: 'verified',
      body: t(
        'Khám phá thành phố bằng Three.js, xem địa danh GLB có hiệu chỉnh vị trí và tạo mô hình từ chữ hoặc ảnh qua tác vụ nền Meshy.',
        'Three.js interactive city hero with radar-pulse pins, GLB landmark viewer with spatial calibration, and background Meshy 3D text/image-to-mesh generation worker.',
      ),
      evidence: 'apps/web/src/components/3d/',
    },
  ]
  return { CAPABILITIES }
}

const vietnamese = build(true)
const english = build(false)
export const capabilitiesFor = (vi: boolean) => (vi ? vietnamese : english)
