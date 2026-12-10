import { useState } from 'react'
import { Box, CalendarCheck, Compass, Database, Navigation, Sparkles } from 'lucide-react'
import { Badge, Button, Card, CardHeader, MapShell, Modal, PageHeader, type PortalMapLayer } from '../../components/ui'
import { PAGE7_PILOT_MOCK, useSharedSelection } from '../../lib/sharedState'

type PortalModuleSpec = {
  code: 'M1' | 'M2' | 'M3' | 'M4' | 'M5'
  title: string
  owner: string
  contract: string
  description: string
  endpoints: string[]
  icon: typeof Database
}

const PORTAL_MODULES: PortalModuleSpec[] = [
  {
    code: 'M1',
    title: 'POI & Entrance QA (H3 Res 9)',
    owner: 'M1 Data & Admin QA',
    contract: 'POI · POIEntrance · POIFootprint · Evidence · PlaceImportBatch',
    description: 'Kiểm định POI đa nguồn, gắn cổng tiếp cận poi_entrances, chỉ mục lục giác H3 Res 9 và nhật ký phiên bản.',
    endpoints: ['/api/admin/places', '/api/admin/place-imports', '/api/admin/duplicates'],
    icon: Database,
  },
  {
    code: 'M2',
    title: 'Smart Routing Matrix & Weather/Flood Guard',
    owner: 'M2 Routing Engine',
    contract: 'RouteRequest · MatrixResult (distance_m, duration_s, status, network_version)',
    description: 'Kiểm tra ma trận khoảng cách theo mét/giây, chế độ di chuyển và cảnh báo thời tiết/ngập.',
    endpoints: ['/api/routing/road', '/api/routing/capabilities', '/api/ml/location-context'],
    icon: Navigation,
  },
  {
    code: 'M3',
    title: 'AI Concierge & Experience Ranker Gate',
    owner: 'M3 AI & Ranking',
    contract: 'StructuredTripRequest · session_revision · Prompt Workflow',
    description: 'Quản lý prompt AI, ngữ cảnh hội thoại đa lượt và trạng thái triển khai mô hình xếp hạng.',
    endpoints: ['/api/admin/ai/prompts', '/api/chat/status', '/api/ml/status'],
    icon: Sparkles,
  },
  {
    code: 'M4',
    title: '3D Digital Twin & GeoViz Registry',
    owner: 'M4 3D GeoViz',
    contract: 'GeoJSON / GLB Registry · Calibration · Landmark Stories',
    description: 'Quản lý mô hình 3D GLB, thông số hiệu chuẩn vị trí/độ cao trên nền SRID 4326 và câu chuyện địa danh.',
    endpoints: ['/api/models-3d/calibration', '/api/landmark-stories', '/api/meshy/jobs'],
    icon: Box,
  },
  {
    code: 'M5',
    title: 'Slot-Aware Planner, Booking & B2B Quotes',
    owner: 'M5 Planner & B2B',
    contract: 'PlanPreview · ItineraryLeg · Booking Hold (15m) · Operator Quotes',
    description: 'Điều phối lịch trình có ràng buộc khung giờ, giữ chỗ đặt chỗ, tái lập kế hoạch và báo giá tour.',
    endpoints: ['/api/itineraries/preview', '/api/provider/me/bookings', '/api/operator/quotes'],
    icon: CalendarCheck,
  },
]

export function AdminModuleHubPage() {
  const [layer, setLayer] = useState<PortalMapLayer>('h3')
  const [selected, setSelected] = useState<PortalModuleSpec | null>(null)
  const { selection, selectPOI, selectPlan, selectLeg, resetSelection } = useSharedSelection()

  return (
    <div className="space-y-6">
      <PageHeader
        title="M1–M5 GeoAI Hub (Placeholder)"
        description="Không gian màn hình khung cho 5 phân hệ chuyên sâu trên UrbanNexaAI Portal, chuẩn hóa theo thiết kế M0-23."
      />

      <Card className="overflow-hidden border-slate-800 bg-[#06101E] text-white">
        <div className="grid items-center gap-6 md:grid-cols-[1.1fr_1fr]">
          <img src="/banner.jpg" alt="UrbanNexaAI — Intelligent GeoAI Platform" className="h-56 w-full object-cover md:h-64" />
          <div className="space-y-3 p-6">
            <Badge tone="green" dot>UrbanNexaAI · M0-23 Ready</Badge>
            <h2 className="text-xl font-bold text-white">Kiến trúc 5 phân hệ GeoAI Du lịch</h2>
            <p className="text-sm text-slate-300">
              Bảo toàn toàn bộ route quản trị/đối tác/điều hành hiện có và sẵn sàng gắn module nghiệp vụ M1–M5 theo đúng hợp đồng API/DB.
            </p>
          </div>
        </div>
      </Card>

      <MapShell
        title="GeoAI Map & H3 Res 9 QA Canvas Placeholder"
        subtitle="Pilot Zones: Tân Định · Sài Gòn · Bến Thành · Cầu Ông Lãnh"
        activeLayer={layer}
        onLayerChange={setLayer}
      >
        <div className="grid gap-4 p-6 sm:grid-cols-2 lg:grid-cols-4">
          {PAGE7_PILOT_MOCK.map((cell) => {
            const active = selection.selectedPOIId === cell.poi_id
            return (
              <button
                key={cell.poi_id}
                type="button"
                onClick={() => selectPOI(cell.poi_id, cell.entrance_id)}
                className={`rounded-xl border p-4 text-left transition ${active ? 'border-emerald-400 bg-emerald-950/60' : 'border-slate-800 bg-[#0B192C] hover:border-slate-600'}`}
              >
                <div className="flex items-center justify-between text-xs text-emerald-400">
                  <span className="inline-flex items-center gap-1 font-semibold"><Compass className="h-3.5 w-3.5" /> {cell.ward}</span>
                  <span>{layer.toUpperCase()}</span>
                </div>
                <p className="mt-1.5 text-xs font-medium text-white">{cell.name}</p>
                <p className="mt-1 font-mono text-[11px] text-slate-300">{cell.h3}</p>
              </button>
            )
          })}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 bg-[#0B192C] px-6 py-3 text-xs text-slate-300">
          <span className="font-mono">
            Store: POI={selection.selectedPOIId ?? 'null'} | Ent={selection.selectedEntranceId ?? 'null'} | Plan={selection.selectedPlanId ?? 'null'} (v{selection.planVersion ?? '-'}) | Leg={selection.selectedLegId ?? 'null'}
          </span>
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" onClick={() => { selectPlan('itin-mock-001', 1); selectLeg('leg-1-buu-dien-to-dinh') }}>
              Nạp Plan & Leg mẫu
            </Button>
            <Button size="sm" variant="ghost" onClick={resetSelection}>Reset</Button>
          </div>
        </div>
      </MapShell>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {PORTAL_MODULES.map((mod) => (
          <Card key={mod.code}>
            <CardHeader
              title={<span className="flex items-center gap-2"><Badge tone="brand">{mod.code}</Badge> {mod.title}</span>}
              description={mod.owner}
            />
            <div className="space-y-4 p-5">
              <p className="text-sm text-slate-600">{mod.description}</p>
              <Button variant="secondary" size="sm" onClick={() => setSelected(mod)}>
                Xem hợp đồng tích hợp
              </Button>
            </div>
          </Card>
        ))}
      </div>

      <Modal
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected ? `${selected.code} — ${selected.title}` : ''}
        description={selected?.contract}
        footer={<Button variant="secondary" onClick={() => setSelected(null)}>Đóng</Button>}
      >
        {selected && (
          <div className="space-y-3 text-sm text-slate-700">
            <p>{selected.description}</p>
            <div>
              <p className="font-semibold text-slate-900">Endpoints & Hợp đồng:</p>
              <ul className="mt-2 list-disc space-y-1 pl-5 font-mono text-xs text-slate-600">
                {selected.endpoints.map((ep) => <li key={ep}>{ep}</li>)}
              </ul>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
