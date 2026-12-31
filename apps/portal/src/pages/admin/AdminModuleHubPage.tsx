import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Box, CalendarCheck, Compass, Database, Hexagon, Navigation, Sparkles } from 'lucide-react'
import { useAuth } from '../../auth/AuthContext'
import { Button, MapShell, Modal, PageHeader, type PortalMapLayer } from '../../components/ui'
import { PAGE7_PILOT_MOCK, useSharedSelection } from '../../lib/sharedState'

type Role = 'admin' | 'provider' | 'operator'
type PortalModuleSpec = {
  id: string
  hue: string
  title: string
  description: string
  contract: string
  endpoints: string[]
  icon: typeof Database
  links: Partial<Record<Role, [to: string, label: string]>>
}

const PORTAL_MODULES: PortalModuleSpec[] = [
  {
    id: 'geo-catalog',
    hue: 'pink',
    title: 'Địa điểm và ranh giới',
    description: 'Kiểm tra địa điểm từ nhiều nguồn, cổng vào, phường và những cặp trùng nhau trước khi đưa lên bản đồ.',
    contract: 'POI, POIEntrance, POIFootprint, AdministrativeBoundary, AdminH3Lookup',
    endpoints: ['/api/catalog/pois', '/api/h3/cells', '/api/boundaries/geojson', '/api/admin/geo-catalog/dashboard'],
    icon: Database,
    links: { admin: ['/admin/geo-catalog', 'Mở danh mục'], provider: ['/partner/places', 'Địa điểm của bạn'] },
  },
  {
    id: 'itinerary-planner',
    hue: 'orange',
    title: 'Lịch trình, giữ chỗ và báo giá',
    description: 'Xếp lịch theo giờ mở cửa, giữ chỗ cho khách trong lúc cơ sở xác nhận và soạn báo giá tour.',
    contract: 'PlanPreview, ItineraryLeg, Booking Hold (15m), Operator Quotes',
    endpoints: ['/api/itineraries/preview', '/api/provider/me/bookings', '/api/operator/quotes'],
    icon: CalendarCheck,
    links: { provider: ['/partner/bookings', 'Mở đặt chỗ'], operator: ['/operator/quotes', 'Mở báo giá'] },
  },
  {
    id: 'smart-routing',
    hue: 'teal',
    title: 'Đường đi và cảnh báo ngập',
    description: 'Tính quãng đường, thời gian theo từng phương tiện và báo trước nơi có nguy cơ ngập.',
    contract: 'RouteRequest, MatrixResult (distance_m, duration_sec, status, network_version)',
    endpoints: ['/api/routing/road', '/api/routing/capabilities', '/api/ml/location-context'],
    icon: Navigation,
    links: { admin: ['/admin/flood-risk', 'Mở dự báo ngập'] },
  },
  {
    id: 'ai-concierge',
    hue: 'plum',
    title: 'Trợ lý du lịch',
    description: 'Trò chuyện với khách, nhớ yêu cầu qua nhiều lượt và gợi ý trải nghiệm hợp với từng người.',
    contract: 'TurnIn, Brief, SSE, Prompt Workflow',
    endpoints: ['/api/assistant/messages', '/api/assistant/runs', '/api/ai/prompts', '/api/chat/status'],
    icon: Sparkles,
    links: { admin: ['/admin/assistant-runs', 'Xem lượt trò chuyện'], provider: ['/partner/slot-assistant', 'Mở trợ lý cập nhật ca'], operator: ['/operator/quotes/new', 'Soạn báo giá'] },
  },
  {
    id: 'digital-twin-3d',
    hue: 'green',
    title: 'Mô hình 3D và di sản',
    description: 'Đặt mô hình công trình đúng vị trí, đúng độ cao và kèm câu chuyện của từng địa danh.',
    contract: 'GeoJSON / GLB Registry, Calibration, Landmark Stories',
    endpoints: ['/api/digital-twin/scene', '/api/models-3d/calibration', '/api/landmark-stories/{model_id}', '/api/admin/meshy/jobs'],
    icon: Box,
    links: { admin: ['/admin/digital-twin', 'Mở mô hình 3D'] },
  },
]

// Integration contracts and the shared-state inspector are for developers: dev builds or ?debug only.
const showInternals = import.meta.env.DEV || new URLSearchParams(window.location.search).has('debug')

export function AdminModuleHubPage() {
  const [layer, setLayer] = useState<PortalMapLayer>('h3')
  const [selected, setSelected] = useState<PortalModuleSpec | null>(null)
  const { user } = useAuth()
  const { selection, selectPOI, selectPlan, selectLeg, resetSelection } = useSharedSelection()

  return (
    <div className="space-y-6">
      <PageHeader
        title="Trung tâm Tính năng GeoAI"
        description="Năm phần chạy phía sau UrbanNexaAI và nơi bạn làm việc với từng phần."
        actions={user?.role === 'admin' && <Link to="/admin/geo-catalog"><Button icon={Hexagon}>Mở bản đồ H3</Button></Link>}
      />

      <div className="hub">
        {PORTAL_MODULES.map((mod) => {
          const link = mod.links[user?.role as Role]
          return (
            <section key={mod.id} data-hue={mod.hue}>
              <mod.icon size={30} strokeWidth={1.75} aria-hidden="true" />
              <h2>{mod.title}</h2>
              <p>{mod.description}</p>
              {(link || showInternals) && (
                <div>
                  {link && <Link to={link[0]}><Button>{link[1]} <ArrowRight className="h-4 w-4" /></Button></Link>}
                  {showInternals && <Button variant="ghost" onClick={() => setSelected(mod)}>Hợp đồng API</Button>}
                </div>
              )}
            </section>
          )
        })}
      </div>

      {showInternals && <MapShell
        title="Trạng thái chọn dùng chung (chỉ hiện khi phát triển)"
        subtitle="Pilot Zones: Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh"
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
                className={`rounded-xl p-4 text-left transition ${active ? 'bg-plate text-plate-ink' : 'bg-slate-100 hover:bg-slate-200'}`}
              >
                <div className="flex items-center justify-between text-xs ">
                  <span className="inline-flex items-center gap-1 font-semibold"><Compass className="h-3.5 w-3.5" /> {cell.ward}</span>
                  <span>{layer.toUpperCase()}</span>
                </div>
                <p className="mt-1.5 text-xs font-medium">{cell.name}</p>
                <p className="mt-1 font-mono text-xs">{cell.h3}</p>
              </button>
            )
          })}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 px-6 py-3 text-xs">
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
      </MapShell>}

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
