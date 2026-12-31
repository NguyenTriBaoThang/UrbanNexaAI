import { useState } from 'react'
import { Bot, Box, CalendarCheck, Compass, Database, MapPin, Navigation } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button, Card, Modal } from '../components/common/UIKit'
import { MapShell, type MapShellLayer } from '../components/map/MapShell'
import { useTranslation } from '../i18n'
import { PAGE7_PILOT_MOCK, useSharedSelection } from '../lib/sharedState'

type ModuleCardSpec = {
  id: string
  titleVi: string
  titleEn: string
  summaryVi: string
  summaryEn: string
  contract: string
  endpoints: string[]
  ctaTo: string
  ctaLabelVi: string
  ctaLabelEn: string
  icon: typeof Database
}

const MODULES: ModuleCardSpec[] = [
  {
    id: 'poi-data',
    titleVi: 'Danh mục Địa điểm, Cổng vào & Chỉ mục Không gian',
    titleEn: 'Verified Places, Entrances & Spatial Indexing',
    summaryVi: 'Chuẩn hóa địa điểm đa nguồn, cổng vào thực tế, chỉ mục lục giác không gian và quy trình kiểm duyệt chất lượng.',
    summaryEn: 'Multi-source verified POIs, real entrance gates, spatial indexing, and editorial quality review.',
    contract: 'POI · POIEntrance · POIFootprint · ExperienceSlot · Source Evidence',
    endpoints: ['GET /api/pois', 'GET /api/pois/{poi_id}', 'GET /api/experiences/{experience_id}/slots'],
    ctaTo: '/places',
    ctaLabelVi: 'Mở danh mục Địa điểm',
    ctaLabelEn: 'Browse Places',
    icon: Database,
  },
  {
    id: 'smart-routing',
    titleVi: 'Định tuyến giao thông thật & Gợi ý ghé ngang',
    titleEn: 'Street-Network Routing, Weather & Detour Engine',
    summaryVi: 'Tra cứu tuyến đường thực tế, thời gian di chuyển theo phương tiện và tìm điểm ghé thuận tiện dọc hành trình.',
    summaryEn: 'Real street route geometry, travel time by mode, and low-detour stop discovery along your path.',
    contract: 'RouteRequest · RouteResult · MatrixRequest (distance_m, duration_sec, status, network_version)',
    endpoints: ['POST /api/routing/route/detailed', 'GET /api/routing/capabilities', 'POST /api/routing/corridor/search'],
    ctaTo: '/map?tab=directions',
    ctaLabelVi: 'Mở trang Chỉ đường',
    ctaLabelEn: 'Open Directions',
    icon: Navigation,
  },
  {
    id: 'ai-concierge',
    titleVi: 'Trợ lý AI Concierge & Xếp hạng theo ngữ cảnh',
    titleEn: 'AI Travel Concierge & Context Ranking',
    summaryVi: 'Trò chuyện tự nhiên bằng tiếng Việt hoặc tiếng Anh để trích xuất nhu cầu, ngân sách và gợi ý hành trình phù hợp.',
    summaryEn: 'Conversational trip intent understanding, smart destination search, and multi-turn itinerary refinement.',
    contract: 'Tool calls · SSE steps · Trip brief',
    endpoints: ['POST /api/assistant/messages', 'POST /api/assistant/trips', 'GET /api/assistant/runs'],
    ctaTo: '/chat',
    ctaLabelVi: 'Trò chuyện AI Chat',
    ctaLabelEn: 'Open AI Chat',
    icon: Bot,
  },
  {
    id: 'city-3d',
    titleVi: 'Bản đồ 3D Sài Gòn & Mô hình Công trình Biểu tượng',
    titleEn: '3D Saigon Landmarks & Interactive GeoViz',
    summaryVi: 'Quan sát trực quan mô hình 3D Dinh Độc Lập, Bitexco, Nhà thờ Đức Bà, Chợ Bến Thành và câu chuyện di sản.',
    summaryEn: 'Interactive 3D GLB landmarks, building footprints, and curated architectural heritage stories.',
    contract: 'Shared Selection Store · GeoJSON / GLB Registry · Calibration API',
    endpoints: ['GET /api/models-3d/calibration', 'GET /api/landmark-stories/{model_id}', 'GET /api/journey/pilot'],
    ctaTo: '/map?tab=3d',
    ctaLabelVi: 'Mở Bản đồ 3D',
    ctaLabelEn: 'Launch 3D Map',
    icon: Box,
  },
  {
    id: 'trip-planner',
    titleVi: 'Lập lịch trình theo giờ mở cửa & Đặt trải nghiệm',
    titleEn: 'Slot-Aware Trip Planner & Experience Booking',
    summaryVi: 'Kiểm tra tính khả thi theo khung giờ mở cửa thực tế, giữ chỗ trực tuyến và điều chỉnh lịch trình linh hoạt.',
    summaryEn: 'Opening-hour feasibility verification, online reservation holds, and flexible itinerary adjustments.',
    contract: 'PlanPreview · ItineraryVersion · ItineraryLeg · Booking & Quote Lock',
    endpoints: ['POST /api/itineraries/preview', 'POST /api/itineraries/plan', 'POST /api/bookings'],
    ctaTo: '/explore',
    ctaLabelVi: 'Khám phá & Đặt chỗ',
    ctaLabelEn: 'Explore & Reserve',
    icon: CalendarCheck,
  },
]

/** The shared-store inspector is for the team: on in dev, or with ?debug on a deployed build. */
const showInternals = import.meta.env.DEV || new URLSearchParams(window.location.search).has('debug')

export function ModulesHubPage() {
  const { t, locale } = useTranslation()
  const isVi = locale === 'vi'
  const [layer, setLayer] = useState<MapShellLayer>('3d')
  const [activeModal, setActiveModal] = useState<ModuleCardSpec | null>(null)
  const { selection, selectPOI, selectPlan, setPlanVersion, selectLeg, resetSelection } = useSharedSelection()

  return (
    <div className="page-wrap">
      <header className="page-head">
        <h1>{t('modules.title')}</h1>
        <p>{t('modules.desc')}</p>
      </header>

      {showInternals && <div style={{ marginBottom: 28 }}>
        <MapShell
          title={isVi ? 'Không gian Bản đồ GeoAI · Khu vực Pilot TP.HCM' : 'GeoAI Map Shell · HCMC Pilot Area'}
          subtitle={isVi ? 'Chuyển đổi chế độ 2D / 3D Digital Twin / Lưới H3 phân giải 9' : 'Switch between 2D Map / 3D Digital Twin / H3 Resolution 9'}
          activeLayer={layer}
          onLayerChange={setLayer}
          rightControls={
            <Link to="/map?tab=3d" className="ui-btn ui-btn-primary ui-btn-sm">
              <Compass size={14} />
              <span>{t('home.bannerCtaMap')}</span>
            </Link>
          }
        >
          <div style={{ padding: 24, display: 'grid', gap: 16 }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', justifyContent: 'space-between' }}>
              <span className="pilot-ward-pill">
                Layer: {layer === '3d' ? '3D Digital Twin (SRID 4326)' : layer === 'h3' ? 'H3 Resolution 9 Spatial Index' : '2D OSM / Goong Base'}
              </span>
              <span style={{ fontSize: 12.5, color: 'var(--text-muted)' }}>
                {isVi ? 'Đồng bộ trạng thái địa điểm & hành trình trực tiếp' : 'Live synchronized place & itinerary state'}
              </span>
            </div>
            <div className="modules-hub-grid">
              {PAGE7_PILOT_MOCK.pois.map((item) => {
                const isSelected = selection.selectedPOIId === item.poi_id
                return (
                  <Card key={item.poi_id} padded className="bg-[var(--surface-primary)]">
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
                      <strong style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                        <MapPin size={15} className="text-emerald" /> {item.ward}
                      </strong>
                      <span style={{ fontSize: 11, fontFamily: 'monospace', color: 'var(--tx-cyan)' }}>{item.h3_r9}</span>
                    </div>
                    <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 4 }}>{item.name}</div>
                    <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 10 }}>
                      Entrance: <code>{item.entrance_id}</code> · {item.coords}
                    </div>
                    <Button
                      variant={isSelected ? 'primary' : 'secondary'}
                      size="sm"
                      onClick={() => selectPOI(item.poi_id, item.entrance_id)}
                    >
                      {isSelected ? (isVi ? 'Đang chọn (Shared Store)' : 'Selected (Shared Store)') : (isVi ? 'Chọn POI & Cổng' : 'Select POI & Gate')}
                    </Button>
                  </Card>
                )
              })}
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 10, paddingTop: 8, borderTop: '1px solid var(--border-subtle)' }}>
              <div style={{ fontSize: 12.5, fontFamily: 'monospace', color: 'var(--text-secondary)' }}>
                Store: POI={selection.selectedPOIId ?? 'null'} · Ent={selection.selectedEntranceId ?? 'null'} · Plan={selection.selectedPlanId ?? 'null'} (v{selection.planVersion ?? '-'}) · Leg={selection.selectedLegId ?? 'null'}
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    selectPlan(PAGE7_PILOT_MOCK.planPreview.itinerary_id, PAGE7_PILOT_MOCK.planPreview.version)
                    selectLeg(PAGE7_PILOT_MOCK.planPreview.leg_id)
                  }}
                >
                  {isVi ? 'Nạp Plan & Leg mẫu (Trang 7)' : 'Load Sample Plan & Leg'}
                </Button>
                <Button size="sm" variant="secondary" onClick={() => setPlanVersion((selection.planVersion ?? 1) + 1)}>
                  {isVi ? 'Tăng Version +1' : 'Bump Version +1'}
                </Button>
                <Button size="sm" variant="ghost" onClick={resetSelection}>
                  Reset Store
                </Button>
              </div>
            </div>
          </div>
        </MapShell>
      </div>}

      <div className="module-list">
        {MODULES.map((mod) => {
          const Icon = mod.icon
          return (
            <article key={mod.id}>
              <Icon size={28} strokeWidth={1.6} aria-hidden="true" />
              <h2>{isVi ? mod.titleVi : mod.titleEn}</h2>
              <p>{isVi ? mod.summaryVi : mod.summaryEn}</p>
              <div className="action-row">
                <Link to={mod.ctaTo} className="btn-plate">{isVi ? mod.ctaLabelVi : mod.ctaLabelEn}</Link>
                <button type="button" className="btn-line" onClick={() => setActiveModal(mod)}>{t('modules.inspectBtn')}</button>
              </div>
            </article>
          )
        })}
      </div>

      <Modal
        open={activeModal !== null}
        onClose={() => setActiveModal(null)}
        title={activeModal ? (isVi ? activeModal.titleVi : activeModal.titleEn) : ''}
        description={activeModal?.contract}
        footer={
          activeModal ? (
            <>
              <Button variant="secondary" size="sm" onClick={() => setActiveModal(null)}>
                {t('nav.close')}
              </Button>
              <Link to={activeModal.ctaTo} className="ui-btn ui-btn-primary ui-btn-sm" onClick={() => setActiveModal(null)}>
                {isVi ? activeModal.ctaLabelVi : activeModal.ctaLabelEn}
              </Link>
            </>
          ) : null
        }
      >
        {activeModal && (
          <div style={{ display: 'grid', gap: 12 }}>
            <p style={{ margin: 0, color: 'var(--text-secondary)' }}>
              {isVi ? activeModal.summaryVi : activeModal.summaryEn}
            </p>
            <div>
              <strong style={{ fontSize: '0.85rem' }}>API Compatibility Endpoints:</strong>
              <ul style={{ margin: '8px 0 0', paddingLeft: 18, fontFamily: 'monospace', fontSize: '0.82rem' }}>
                {activeModal.endpoints.map((ep) => (
                  <li key={ep}>{ep}</li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
