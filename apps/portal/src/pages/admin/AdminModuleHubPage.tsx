import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Box, CalendarCheck, Compass, Database, Hexagon, Navigation, Sparkles } from 'lucide-react'
import { Badge, Button, Card, CardHeader, MapShell, Modal, PageHeader, type PortalMapLayer } from '../../components/ui'
import { PAGE7_PILOT_MOCK, useSharedSelection } from '../../lib/sharedState'

type PortalModuleSpec = {
  id: string
  category: string
  title: string
  owner: string
  contract: string
  description: string
  endpoints: string[]
  icon: typeof Database
  actionTo?: string
}

const PORTAL_MODULES: PortalModuleSpec[] = [
  {
    id: 'geo-catalog',
    category: 'Dữ liệu Không gian',
    title: 'Quản trị POI, Địa giới & Lưới lục giác H3',
    owner: 'Danh mục Không gian & Kiểm định chất lượng',
    contract: 'POI · POIEntrance · POIFootprint · AdministrativeBoundary · AdminH3Lookup',
    description: 'Kiểm định POI đa nguồn, cổng tiếp cận, lưới lục giác H3 đa độ phân giải kết hợp địa giới hành chính và lọc trùng xuyên biên.',
    endpoints: ['/api/catalog/pois', '/api/h3/cells', '/api/boundaries/geojson', '/api/admin/geo-catalog/dashboard'],
    icon: Database,
    actionTo: '/admin/geo-catalog',
  },
  {
    id: 'smart-routing',
    category: 'Định tuyến',
    title: 'Định tuyến Thông minh & Cảnh báo Ngập',
    owner: 'Động cơ Định tuyến & Thời tiết',
    contract: 'RouteRequest · MatrixResult (distance_m, duration_sec, status, network_version)',
    description: 'Tính toán ma trận khoảng cách theo mét/giây, chế độ di chuyển đa phương thức và cảnh báo thời tiết/ngập.',
    endpoints: ['/api/routing/road', '/api/routing/capabilities', '/api/ml/location-context'],
    icon: Navigation,
    actionTo: '/admin/flood-risk',
  },
  {
    id: 'ai-concierge',
    category: 'Trí tuệ Nhân tạo',
    title: 'Trợ lý Du lịch AI & Xếp hạng Trải nghiệm',
    owner: 'Hội thoại AI & Cá nhân hóa',
    contract: 'StructuredTripRequest · session_revision · Prompt Workflow',
    description: 'Quản lý prompt AI, ngữ cảnh hội thoại đa lượt và trạng thái mô hình xếp hạng trải nghiệm.',
    endpoints: ['/api/admin/ai/prompts', '/api/chat/status', '/api/ml/status'],
    icon: Sparkles,
    actionTo: '/admin/ai-tools',
  },
  {
    id: 'digital-twin-3d',
    category: 'Không gian 3D',
    title: 'Bản sao Số 3D & Di sản Kiến trúc',
    owner: 'Trực quan hóa 3D Đô thị',
    contract: 'GeoJSON / GLB Registry · Calibration · Landmark Stories',
    description: 'Quản lý mô hình 3D GLB, thông số hiệu chuẩn vị trí/độ cao trên nền SRID 4326 và câu chuyện địa danh.',
    endpoints: ['/api/digital-twin/scene', '/api/models-3d/calibration', '/api/landmark-stories', '/api/meshy/jobs'],
    icon: Box,
    actionTo: '/admin/digital-twin',
  },
  {
    id: 'itinerary-planner',
    category: 'Lịch trình & Đặt chỗ',
    title: 'Tối ưu Lịch trình, Giữ chỗ & Báo giá Tour',
    owner: 'Điều phối Lịch trình & Đối tác',
    contract: 'PlanPreview · ItineraryLeg · Booking Hold (15m) · Operator Quotes',
    description: 'Điều phối lịch trình theo khung giờ hoạt động, giữ chỗ đặt dịch vụ, tái lập kế hoạch và báo giá tour.',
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
        title="Trung tâm Tính năng GeoAI"
        description="Không gian điều phối các phân hệ cốt lõi trên UrbanNexaAI Portal."
        actions={
          <Link to="/admin/geo-catalog">
            <Button icon={Hexagon}>Mở Bản đồ H3 & Địa giới</Button>
          </Link>
        }
      />

      <Card className="overflow-hidden border-slate-800 bg-[#06101E] text-white">
        <div className="grid items-center gap-6 md:grid-cols-[1.1fr_1fr]">
          <img src="/banner.jpg" alt="UrbanNexaAI: Intelligent GeoAI Platform" className="h-56 w-full object-cover md:h-64" />
          <div className="space-y-3 p-6">
            <Badge tone="green" dot>UrbanNexaAI: GeoAI Platform</Badge>
            <h2 className="text-xl font-bold text-white">Kiến trúc 5 phân hệ GeoAI Du lịch</h2>
            <p className="text-sm text-slate-300">
              Đồng bộ dữ liệu địa điểm, định tuyến giao thông thực tế, trợ lý AI du lịch, không gian 3D đô thị và điều phối lịch trình đặt chỗ.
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
          <Card key={mod.id}>
            <CardHeader
              title={<span className="flex items-center gap-2"><Badge tone="brand">{mod.category}</Badge> {mod.title}</span>}
              description={mod.owner}
            />
            <div className="space-y-4 p-5">
              <p className="text-sm text-slate-600">{mod.description}</p>
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" size="sm" onClick={() => setSelected(mod)}>
                  Xem hợp đồng tích hợp
                </Button>
                {mod.actionTo && (
                  <Link to={mod.actionTo}>
                    <Button size="sm">Mở công cụ</Button>
                  </Link>
                )}
              </div>
            </div>
          </Card>
        ))}
      </div>

      <Modal
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected ? selected.title : ''}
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
