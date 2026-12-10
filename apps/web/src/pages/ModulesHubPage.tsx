import { useState } from 'react'
import { Bot, Box, CalendarCheck, Compass, Database, MapPin, Navigation } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button, Card, Modal } from '../components/common/UIKit'
import { MapShell, type MapShellLayer } from '../components/map/MapShell'
import { useTranslation } from '../i18n'
import { PAGE7_PILOT_MOCK, useSharedSelection } from '../lib/sharedState'

type ModuleCardSpec = {
  code: 'M1' | 'M2' | 'M3' | 'M4' | 'M5'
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
    code: 'M1',
    titleVi: 'Dữ liệu POI, Entrance & H3 Res 9',
    titleEn: 'POI Data Layer, Entrances & H3 R9 QA',
    summaryVi: 'Chuẩn hóa POI đa nguồn, cổng vào poi_entrances, chỉ mục lục giác H3 phân giải 9 và quy trình duyệt QA.',
    summaryEn: 'Multi-source verified POIs, poi_entrances gates, H3 Resolution 9 indexing, and admin QA approval.',
    contract: 'POI · POIEntrance · POIFootprint · ExperienceSlot · Source Evidence',
    endpoints: ['GET /api/pois', 'GET /api/pois/{poi_id}', 'GET /api/experiences/{id}/slots'],
    ctaTo: '/places',
    ctaLabelVi: 'Mở danh mục Địa điểm',
    ctaLabelEn: 'Browse Places',
    icon: Database,
  },
  {
    code: 'M2',
    titleVi: 'Định tuyến thông minh & Ma trận ETA',
    titleEn: 'Smart Routing, Weather & Matrix Engine',
    summaryVi: 'Tính khoảng cách mét (distance_m) & giây (duration_s) phụ thuộc thời điểm xuất phát cùng ngữ cảnh thời tiết/ngập.',
    summaryEn: 'Time-dependent matrix distances in meters & seconds paired with weather/AQI & flood risk guards.',
    contract: 'RouteRequest · MatrixResult (distance_m, duration_s, status, network_version)',
    endpoints: ['POST /api/routing/road', 'GET /api/routing/capabilities', 'GET /api/ml/location-context'],
    ctaTo: '/planner',
    ctaLabelVi: 'Mở Bộ lập lịch tuyến',
    ctaLabelEn: 'Open Route Planner',
    icon: Navigation,
  },
  {
    code: 'M3',
    titleVi: 'Trợ lý AI Concierge & Xếp hạng',
    titleEn: 'AI Concierge & Context Ranking',
    summaryVi: 'Trích xuất ý định du lịch tự nhiên (StructuredTripRequest), gọi tool tìm điểm & giữ session_revision đồng bộ.',
    summaryEn: 'Conversational intent parsing, tool-calling search, and versioned multi-turn session revision.',
    contract: 'StructuredTripRequest · session_revision · Rule Baseline / ML Gate',
    endpoints: ['GET /api/chat/status', 'POST /api/chat/message', 'POST /api/trips/stream'],
    ctaTo: '/chat',
    ctaLabelVi: 'Trò chuyện AI Concierge',
    ctaLabelEn: 'Open AI Concierge',
    icon: Bot,
  },
  {
    code: 'M4',
    titleVi: 'Bản đồ 3D Digital Twin & GeoViz',
    titleEn: '3D Digital Twin & GeoViz Explorer',
    summaryVi: 'Hiển thị mô hình GLB địa danh, đa giác footprint SRID 4326 và đồng bộ trạng thái selectedPOI / entrance.',
    summaryEn: 'Interactive GLB landmarks, SRID 4326 building footprints, and shared selectedPOI / plan store.',
    contract: 'Shared Selection Store · GeoJSON / GLB Registry · Calibration API',
    endpoints: ['GET /api/models-3d/calibration', 'GET /api/landmark-stories/{model_id}', 'GET /api/journey/pilot'],
    ctaTo: '/map-3d',
    ctaLabelVi: 'Mở Bản đồ 3D',
    ctaLabelEn: 'Launch 3D City',
    icon: Box,
  },
  {
    code: 'M5',
    titleVi: 'Lập lịch Slot-Aware & Booking/B2B',
    titleEn: 'Slot-Aware Planner, Booking & B2B',
    summaryVi: 'Kiểm tra tính khả thi theo khung giờ mở cửa, giữ chỗ 15 phút, replan động và báo giá điều hành tour.',
    summaryEn: 'Slot feasibility verification, 15-min hold & checkout lifecycle, dynamic replan, and B2B quotes.',
    contract: 'PlanPreview · ItineraryVersion · ItineraryLeg · Booking & Quote Lock',
    endpoints: ['POST /api/itineraries/preview', 'POST /api/itineraries/plan', 'POST /api/bookings'],
    ctaTo: '/explore',
    ctaLabelVi: 'Khám phá & Đặt chỗ',
    ctaLabelEn: 'Explore & Reserve',
    icon: CalendarCheck,
  },
]

export function ModulesHubPage() {
  const { t, locale } = useTranslation()
  const isVi = locale === 'vi'
  const [layer, setLayer] = useState<MapShellLayer>('3d')
  const [activeModal, setActiveModal] = useState<ModuleCardSpec | null>(null)
  const { selection, selectPOI, selectPlan, setPlanVersion, selectLeg, resetSelection } = useSharedSelection()

  return (
    <div className="page-wrap" style={{ paddingTop: 28, paddingBottom: 64 }}>
      <div style={{ marginBottom: 24 }}>
        <span className="section-eyebrow">{t('modules.eyebrow')}</span>
        <h1 className="page-heading-3d" style={{ marginTop: 8 }}>{t('modules.title')}</h1>
        <p className="page-subtext-3d" style={{ maxWidth: 760, marginTop: 10, color: 'var(--text-muted)' }}>
          {t('modules.desc')}
        </p>
      </div>

      <div style={{ marginBottom: 28 }}>
        <MapShell
          title={isVi ? 'Không gian Bản đồ GeoAI · Khu vực Pilot TP.HCM' : 'GeoAI Map Shell · HCMC Pilot Area'}
          subtitle={isVi ? 'Chuyển đổi chế độ 2D / 3D Digital Twin / Lưới H3 phân giải 9' : 'Switch between 2D Map / 3D Digital Twin / H3 Resolution 9'}
          activeLayer={layer}
          onLayerChange={setLayer}
          rightControls={
            <Link to="/map-3d" className="ui-btn ui-btn-primary ui-btn-sm">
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
                {isVi ? 'Trạng thái: Placeholder chuẩn hợp đồng M0-23' : 'Status: M0-23 Contract Placeholder Ready'}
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
      </div>

      <div className="modules-hub-grid">
        {MODULES.map((mod) => {
          const Icon = mod.icon
          return (
            <Card key={mod.code}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
                <span className="pilot-ward-pill">{mod.code}</span>
                <Icon size={18} className="text-emerald" aria-hidden="true" />
              </div>
              <h2 style={{ fontSize: '1.1rem', fontWeight: 700, margin: '0 0 8px' }}>
                {isVi ? mod.titleVi : mod.titleEn}
              </h2>
              <p style={{ fontSize: '0.88rem', color: 'var(--text-muted)', margin: '0 0 14px' }}>
                {isVi ? mod.summaryVi : mod.summaryEn}
              </p>
              <div style={{ fontSize: '0.78rem', color: 'var(--tx-cyan)', marginBottom: 14 }}>
                {t('modules.statusPlanned')}
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                <Link to={mod.ctaTo} className="ui-btn ui-btn-primary ui-btn-sm">
                  {isVi ? mod.ctaLabelVi : mod.ctaLabelEn}
                </Link>
                <Button variant="secondary" size="sm" onClick={() => setActiveModal(mod)}>
                  {t('modules.inspectBtn')}
                </Button>
              </div>
            </Card>
          )
        })}
      </div>

      <Modal
        open={activeModal !== null}
        onClose={() => setActiveModal(null)}
        title={activeModal ? `${activeModal.code} — ${isVi ? activeModal.titleVi : activeModal.titleEn}` : ''}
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
