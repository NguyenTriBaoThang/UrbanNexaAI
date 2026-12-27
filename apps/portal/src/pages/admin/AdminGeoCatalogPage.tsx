import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CircleMarker, MapContainer, Polygon, Popup, useMapEvents } from 'react-leaflet'
import { GoongTileLayer } from '../../components/GoongTileLayer'
import 'leaflet/dist/leaflet.css'
import {
  Activity,
  CheckCircle2,
  ClipboardList,
  Download,
  GitCompare,
  Hexagon,
  History,
  Layers,
  MapPin,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react'
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  Drawer,
  EmptyState,
  Field,
  Input,
  PageHeader,
  Select,
  Spinner,
  StatCard,
  StatusBadge,
  Tabs,
  Textarea,
  Toggle,
  useToast,
} from '../../components/ui'
import { errorMessage } from '../../lib/api'
import {
  adminGeoCatalogApi,
  type AdministrativeUnitItem,
  type BoundaryFeatureCollection,
  type DuplicateCandidateItem,
  type GeoCatalogPOI,
  type GeoDashboardSummary,
  type H3CellDetailResponse,
  type H3CellSummary,
  type ImpactPreviewResult,
  type KpiReportResponse,
  type POIVersionRecord,
  type SpatialTaskItem,
} from '../../lib/adminGeoCatalog'

type WorkspaceTab = 'map' | 'editor' | 'duplicates' | 'tasks' | 'analytics'

const SAIGON_CENTER: [number, number] = [10.7769, 106.7009]
const WARD_COLORS = ['#0f766e', '#b45309', '#1d4ed8', '#7c3aed', '#be123c']

function ringToLatLngs(ring: number[][]): [number, number][] {
  return ring.map(([lon, lat]) => [lat, lon])
}

function geometryToOuterRings(
  geometry: BoundaryFeatureCollection['features'][number]['geometry'],
): [number, number][][] {
  if (geometry.type === 'Polygon') {
    const coords = geometry.coordinates as number[][][]
    return coords.length ? [ringToLatLngs(coords[0])] : []
  }
  const multi = geometry.coordinates as number[][][][]
  return multi.filter((poly) => poly.length > 0).map((poly) => ringToLatLngs(poly[0]))
}

function MapZoomObserver({ onZoomChange }: { onZoomChange: (zoom: number) => void }) {
  useMapEvents({
    zoomend: (event) => {
      onZoomChange(event.target.getZoom())
    },
  })
  return null
}

function resolutionFromZoom(zoom: number): number {
  if (zoom < 14) return 8
  if (zoom < 16) return 9
  return 10
}

const CLASSIFICATION_LABELS: Record<DuplicateCandidateItem['classification'], [string, 'red' | 'amber' | 'brand' | 'gray']> = {
  likely_duplicate: ['Khả năng trùng cao', 'red'],
  distinct_branch: ['Khác chi nhánh', 'brand'],
  same_building_distinct: ['Khác điểm trong cùng tòa nhà', 'amber'],
  uncertain: ['Cần đối chiếu thêm', 'gray'],
}

export function AdminGeoCatalogPage() {
  const toast = useToast()
  const [searchParams] = useSearchParams()
  const requestedPoi = searchParams.get('poi')
  const requestedVersion = Number(searchParams.get('version'))
  const [reviewVersion, setReviewVersion] = useState<number>()
  const [tab, setTab] = useState<WorkspaceTab>(requestedPoi ? 'editor' : 'map')
  const [loading, setLoading] = useState(true)
  const [busyAction, setBusyAction] = useState<string | null>(null)

  // Dashboard, units, boundaries, cells, and POIs
  const [dashboard, setDashboard] = useState<GeoDashboardSummary | null>(null)
  const [units, setUnits] = useState<AdministrativeUnitItem[]>([])
  const [boundaries, setBoundaries] = useState<BoundaryFeatureCollection | null>(null)
  const [cells, setCells] = useState<H3CellSummary[]>([])
  const [pois, setPois] = useState<GeoCatalogPOI[]>([])

  // Map controls
  const [autoZoomRes, setAutoZoomRes] = useState(true)
  const [mapZoom, setMapZoom] = useState(14)
  const [manualRes, setManualRes] = useState(9)
  const [selectedWardId, setSelectedWardId] = useState('')
  const [showBoundaries, setShowBoundaries] = useState(true)
  const [showH3Grid, setShowH3Grid] = useState(true)
  const [showPois, setShowPois] = useState(true)
  const [hideEmptyCells, setHideEmptyCells] = useState(false)

  // Cell drawer
  const [selectedCell, setSelectedCell] = useState<H3CellDetailResponse | null>(null)
  const [cellLoading, setCellLoading] = useState(false)

  // Editor state
  const [editingPoi, setEditingPoi] = useState<GeoCatalogPOI | null>(null)
  const [formName, setFormName] = useState('')
  const [formAliases, setFormAliases] = useState('')
  const [formCategory, setFormCategory] = useState('attraction')
  const [formLat, setFormLat] = useState('10.7769')
  const [formLon, setFormLon] = useState('106.7009')
  const [formAddress, setFormAddress] = useState('')
  const [formHours, setFormHours] = useState('')
  const [formSourceUrl, setFormSourceUrl] = useState('')
  const [formReason, setFormReason] = useState('Cập nhật tọa độ và thông tin thực địa')
  const [draftPreview, setDraftPreview] = useState<Record<string, unknown> | null>(null)
  const [impactPreview, setImpactPreview] = useState<ImpactPreviewResult | null>(null)
  const [versions, setVersions] = useState<POIVersionRecord[]>([])
  const [rollbackReason, setRollbackReason] = useState('')
  const [entLabel, setEntLabel] = useState('Cổng chính')
  const [entType, setEntType] = useState<'main' | 'pedestrian' | 'dropoff' | 'wheelchair' | 'ticket_gate'>('main')
  const [entLat, setEntLat] = useState('')
  const [entLon, setEntLon] = useState('')

  // Duplicates state
  const [duplicates, setDuplicates] = useState<DuplicateCandidateItem[]>([])
  const [crossBorderOnly, setCrossBorderOnly] = useState(false)
  const [scanRadius, setScanRadius] = useState('120')

  // Tasks & package import state
  const [tasks, setTasks] = useState<SpatialTaskItem[]>([])
  const [taskTitle, setTaskTitle] = useState('')
  const [taskCellsInput, setTaskCellsInput] = useState('')
  const [taskWardId, setTaskWardId] = useState('')
  const [taskBorderRule, setTaskBorderRule] = useState<'dominant_overlap' | 'explicit_intersection' | 'primary_ward'>('dominant_overlap')
  const [importSource, setImportSource] = useState('osm-saigon-field-pack')
  const [importJsonText, setImportJsonText] = useState(
    JSON.stringify(
      [
        {
          external_id: 'sg-cafe-hem-01',
          name: 'Cà phê Vợt Hẻm Phan Đình Phùng',
          category: 'cafe',
          latitude: 10.7885,
          longitude: 106.6912,
          address: '330 Phan Đình Phùng, Phường Tân Định',
          opening_hours: '06:00-21:30',
          source_url: 'https://www.openstreetmap.org',
          license: 'ODbL-1.0',
        },
      ],
      null,
      2,
    ),
  )
  const [importResult, setImportResult] = useState<Record<string, unknown> | null>(null)

  // KPI & benchmark
  const [kpiReport, setKpiReport] = useState<KpiReportResponse | null>(null)
  const [benchmarkReport, setBenchmarkReport] = useState<Record<string, unknown> | null>(null)

  const effectiveRes = autoZoomRes ? resolutionFromZoom(mapZoom) : manualRes
  const activeWards = useMemo(() => units.filter((u) => u.level === 'ward' && u.status === 'active'), [units])

  const loadWorkspace = useCallback(async () => {
    setLoading(true)
    try {
      const [dashData, unitList, boundaryGeo, poiRes] = await Promise.all([
        adminGeoCatalogApi.dashboard(),
        adminGeoCatalogApi.listUnits(),
        adminGeoCatalogApi.getBoundariesGeoJson(),
        adminGeoCatalogApi.searchPois({ page_size: 120, admin_unit_id: selectedWardId || undefined }),
      ])
      setDashboard(dashData)
      setUnits(unitList)
      setBoundaries(boundaryGeo)
      setPois(poiRes.items)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setLoading(false)
    }
  }, [selectedWardId, toast])

  const loadH3Grid = useCallback(async () => {
    try {
      const res = await adminGeoCatalogApi.listH3Cells({
        resolution: effectiveRes,
        admin_unit_id: selectedWardId || undefined,
        include_empty: !hideEmptyCells,
      })
      setCells(res.cells)
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }, [effectiveRes, hideEmptyCells, selectedWardId, toast])

  useEffect(() => {
    void loadWorkspace()
  }, [loadWorkspace])

  useEffect(() => {
    void loadH3Grid()
  }, [loadH3Grid])

  useEffect(() => {
    if (tab === 'duplicates') {
      adminGeoCatalogApi
        .listDuplicates({ cross_border_only: crossBorderOnly })
        .then((res) => setDuplicates(res.items))
        .catch((err) => toast.error(errorMessage(err)))
    } else if (tab === 'tasks') {
      adminGeoCatalogApi
        .listTasks()
        .then((res) => setTasks(res.items))
        .catch((err) => toast.error(errorMessage(err)))
    } else if (tab === 'analytics') {
      adminGeoCatalogApi
        .kpiReport()
        .then(setKpiReport)
        .catch((err) => toast.error(errorMessage(err)))
    }
  }, [tab, crossBorderOnly, toast])

  const inspectCell = async (cellId: string) => {
    setCellLoading(true)
    try {
      const detail = await adminGeoCatalogApi.getH3CellDetail(cellId)
      setSelectedCell(detail)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setCellLoading(false)
    }
  }

  const startEditingPoi = async (poi: GeoCatalogPOI | null, version?: number) => {
    setReviewVersion(version)
    setSelectedCell(null)
    setDraftPreview(null)
    setImpactPreview(null)
    if (!poi) {
      setEditingPoi(null)
      setFormName('')
      setFormAliases('')
      setFormCategory('attraction')
      setFormLat('10.7769')
      setFormLon('106.7009')
      setFormAddress('')
      setFormHours('')
      setFormSourceUrl('')
      setVersions([])
      setTab('editor')
      return
    }
    setEditingPoi(poi)
    setFormName(poi.name)
    setFormAliases(poi.aliases.join(', '))
    setFormCategory(poi.category)
    setFormLat(String(poi.latitude))
    setFormLon(String(poi.longitude))
    setFormAddress(poi.address)
    setFormHours(poi.opening_hours ?? '')
    setFormSourceUrl(poi.source_url ?? '')
    setEntLat(String(poi.latitude))
    setEntLon(String(poi.longitude))
    setTab('editor')
    try {
      const verData = await adminGeoCatalogApi.listVersions(poi.id)
      setVersions(verData.versions)
    } catch {
      setVersions([])
    }
  }

  useEffect(() => {
    if (!requestedPoi) return
    let live = true
    adminGeoCatalogApi.searchPois({ id: requestedPoi }).then(async ({ items }) => {
      if (!live) return
      if (!items[0]) return toast.error('Không tìm thấy POI.')
      const poi = items[0]
      if (!requestedVersion) return startEditingPoi(poi)
      const { versions } = await adminGeoCatalogApi.listVersions(poi.id)
      if (!live) return
      const draft = versions.find(v => v.version_number === requestedVersion && v.status === 'draft')
      if (!draft) return toast.error('Phiên bản này không còn ở trạng thái nháp.')
      const fields = draft.snapshot
      await startEditingPoi({
        ...poi,
        name: String(fields.name ?? poi.name),
        latitude: Number(fields.latitude ?? poi.latitude),
        longitude: Number(fields.longitude ?? poi.longitude),
        category: String(fields.category ?? poi.category),
        address: String(fields.address ?? poi.address),
        opening_hours: 'opening_hours' in fields ? String(fields.opening_hours ?? '') : poi.opening_hours,
      }, draft.version_number)
    }).catch(error => { if (live) toast.error(errorMessage(error)) })
    return () => { live = false }
  }, [requestedPoi, requestedVersion, toast])

  const handleRebuildBoundaries = async () => {
    setBusyAction('rebuild')
    try {
      await adminGeoCatalogApi.seedPilotBoundaries()
      await adminGeoCatalogApi.rebuildLookup()
      toast.success('Đã đồng bộ địa giới phường và chỉ mục lục giác H3.')
      await Promise.all([loadWorkspace(), loadH3Grid()])
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleProcessOutbox = async () => {
    setBusyAction('outbox')
    try {
      const res = await adminGeoCatalogApi.processOutbox()
      toast.success(
        `Đã phát tán ${res.processed_count} sự kiện, làm mới ${res.affected_itinerary_ids.length} lịch trình, bảo toàn ${res.preserved_confirmed_booking_ids.length} booking.`,
      )
      await loadWorkspace()
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleSaveDraft = async () => {
    const lat = Number(formLat)
    const lon = Number(formLon)
    if (!formName.trim() || !Number.isFinite(lat) || !Number.isFinite(lon)) {
      toast.error('Vui lòng nhập tên địa điểm và tọa độ hợp lệ.')
      return
    }
    setBusyAction('draft')
    try {
      const res = await adminGeoCatalogApi.saveDraft({
        poi_id: editingPoi?.id ?? null,
        expected_revision: editingPoi?.data_revision ?? null,
        name: formName.trim(),
        aliases: formAliases
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        category: formCategory,
        latitude: lat,
        longitude: lon,
        address: formAddress.trim(),
        opening_hours: formHours.trim() || null,
        source_url: formSourceUrl.trim() || null,
        reason: formReason.trim() || 'Cập nhật bản nháp',
      })
      setDraftPreview(res.preview as Record<string, unknown>)
      if (editingPoi) setReviewVersion(res.draft_version_number)
      toast.success(`Đã lưu bản nháp v${res.draft_version_number} (chưa ảnh hưởng dữ liệu công khai).`)
      if (editingPoi) {
        const verData = await adminGeoCatalogApi.listVersions(editingPoi.id)
        setVersions(verData.versions)
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleImpactPreview = async () => {
    if (!editingPoi) return
    setBusyAction('impact')
    try {
      const res = await adminGeoCatalogApi.previewImpact(editingPoi.id, {
        proposed_lat: Number(formLat),
        proposed_lon: Number(formLon),
        mode: 'walking',
      })
      setImpactPreview(res)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handlePublishPoi = async () => {
    if (!editingPoi) return
    setBusyAction('publish')
    try {
      const res = await adminGeoCatalogApi.publishPoi(editingPoi.id, {
        expected_revision: editingPoi.data_revision,
        version_number: reviewVersion,
        reason: formReason.trim() || 'Duyệt phát hành chính thức',
      })
      toast.success(`Đã phát hành phiên bản v${res.published_version} (${res.catalog_version}).`)
      await Promise.all([loadWorkspace(), loadH3Grid()])
      const refreshed = await adminGeoCatalogApi.searchPois({ id: editingPoi.id })
      if (refreshed.items[0]) {
        await startEditingPoi(refreshed.items[0])
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleRollbackVersion = async (targetVer: number) => {
    if (!editingPoi) return
    if (!rollbackReason.trim() || rollbackReason.trim().length < 3) {
      toast.error('Vui lòng nhập lý do hoàn tác tối thiểu 3 ký tự.')
      return
    }
    setBusyAction(`rollback-${targetVer}`)
    try {
      const res = await adminGeoCatalogApi.rollbackPoi(editingPoi.id, {
        target_version_number: targetVer,
        expected_revision: editingPoi.data_revision,
        reason: rollbackReason.trim(),
      })
      toast.success(`Đã hoàn tác về bản chụp v${targetVer} bằng phiên bản mới v${res.published_version}.`)
      setRollbackReason('')
      const refreshed = await adminGeoCatalogApi.searchPois({ id: editingPoi.id })
      if (refreshed.items[0]) await startEditingPoi(refreshed.items[0])
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleAddEntrance = async () => {
    if (!editingPoi) return
    const lat = Number(entLat)
    const lon = Number(entLon)
    if (!entLabel.trim() || !Number.isFinite(lat) || !Number.isFinite(lon)) {
      toast.error('Nhập nhãn cổng vào và tọa độ hợp lệ.')
      return
    }
    setBusyAction('add-ent')
    try {
      await adminGeoCatalogApi.createEntrance(editingPoi.id, {
        label: entLabel.trim(),
        access_type: entType,
        latitude: lat,
        longitude: lon,
        is_primary: editingPoi.entrances.length === 0,
      })
      toast.success('Đã thêm cổng tiếp cận mới.')
      const refreshed = await adminGeoCatalogApi.searchPois({ id: editingPoi.id })
      if (refreshed.items[0]) setEditingPoi(refreshed.items[0])
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleDeleteEntrance = async (entranceId: string) => {
    if (!editingPoi) return
    setBusyAction(`del-ent-${entranceId}`)
    try {
      await adminGeoCatalogApi.deleteEntrance(entranceId)
      toast.success('Đã ẩn cổng vào (bảo toàn tham chiếu lịch trình cũ).')
      const refreshed = await adminGeoCatalogApi.searchPois({ id: editingPoi.id })
      if (refreshed.items[0]) setEditingPoi(refreshed.items[0])
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleScanDuplicates = async () => {
    setBusyAction('scan-dup')
    try {
      const res = await adminGeoCatalogApi.scanDuplicates({
        radius_m: Number(scanRadius) || 120,
        min_score: 0.45,
      })
      toast.success(
        `Đã quét ${res.pairs_evaluated} cặp lân cận, phát hiện ${res.candidates_created} cặp mới (${res.cross_border_candidates} cặp xuyên ranh giới).`,
      )
      const list = await adminGeoCatalogApi.listDuplicates({ cross_border_only: crossBorderOnly })
      setDuplicates(list.items)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleDuplicateDecision = async (
    candidateId: string,
    decision: 'merge' | 'keep_both' | 'split',
    canonicalPoiId?: string,
  ) => {
    setBusyAction(`dup-${candidateId}`)
    try {
      await adminGeoCatalogApi.decideDuplicate(candidateId, {
        decision,
        canonical_poi_id: canonicalPoiId,
        note: 'Xử lý từ hàng đợi đối chiếu không gian',
      })
      toast.success('Đã cập nhật quyết định xử lý bản ghi trùng.')
      const list = await adminGeoCatalogApi.listDuplicates({ cross_border_only: crossBorderOnly })
      setDuplicates(list.items)
      await loadWorkspace()
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleCreateTask = async () => {
    const parsedCells = taskCellsInput
      .split(/[\s,;]+/)
      .map((c) => c.trim().toLowerCase())
      .filter(Boolean)
    if (!taskTitle.trim() || parsedCells.length === 0) {
      toast.error('Nhập tiêu đề gói công việc và ít nhất 1 mã ô H3.')
      return
    }
    setBusyAction('create-task')
    try {
      await adminGeoCatalogApi.createTask({
        title: taskTitle.trim(),
        scope_type: taskWardId ? 'cell_unit_intersection' : 'h3_cluster',
        h3_cells: parsedCells,
        admin_unit_id: taskWardId || null,
        border_rule: taskBorderRule,
        missing_fields_focus: ['opening_hours', 'entrances', 'source'],
      })
      toast.success('Đã tạo gói phân công địa bàn.')
      setTaskTitle('')
      setTaskCellsInput('')
      const list = await adminGeoCatalogApi.listTasks()
      setTasks(list.items)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleAdvanceTask = async (task: SpatialTaskItem, nextStatus: SpatialTaskItem['status']) => {
    setBusyAction(`task-${task.id}`)
    try {
      await adminGeoCatalogApi.updateTask(task.id, {
        status: nextStatus,
        note: `Chuyển trạng thái sang ${nextStatus}`,
      })
      const list = await adminGeoCatalogApi.listTasks()
      setTasks(list.items)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleImportPackage = async () => {
    setBusyAction('import-pkg')
    try {
      const records = JSON.parse(importJsonText)
      if (!Array.isArray(records) || records.length === 0) {
        toast.error('Dữ liệu JSON phải là mảng chứa ít nhất 1 bản ghi.')
        return
      }
      const res = await adminGeoCatalogApi.importStagingPackage({
        source_name: importSource.trim() || 'field-survey-pack',
        records,
      })
      setImportResult(res as Record<string, unknown>)
      toast.success(`Đã nạp gói dữ liệu vào vùng đệm kiểm định (${res.total_in_batch} bản ghi).`)
    } catch (error) {
      toast.error(error instanceof SyntaxError ? 'Định dạng JSON chưa hợp lệ.' : errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleExportCsv = async () => {
    setBusyAction('csv')
    try {
      const csvText = await adminGeoCatalogApi.downloadCsv()
      const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = 'urbannexa_geo_catalog_report.csv'
      anchor.click()
      URL.revokeObjectURL(url)
      toast.success('Đã tải xuống báo cáo CSV.')
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  const handleRunBenchmark = async () => {
    setBusyAction('benchmark')
    try {
      const report = await adminGeoCatalogApi.runBenchmark()
      setBenchmarkReport(report)
      toast.success('Đã hoàn tất đo kiểm truy vấn không gian lai.')
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusyAction(null)
    }
  }

  if (loading && !dashboard) return <Spinner label="Đang tải không gian bản đồ H3 & địa giới…" />

  const covOverall = dashboard?.spatial_coverage.overall_deduplicated

  return (
    <>
      <PageHeader
        title="Bản đồ H3 & Quản trị Địa giới"
        description="Quản trị lưới lục giác H3 đa độ phân giải, ranh giới phường, kiểm duyệt cổng tiếp cận, lọc trùng xuyên biên và theo dõi độ phủ không gian."
        actions={
          <>
            <Button
              variant="secondary"
              icon={RefreshCw}
              loading={busyAction === 'rebuild'}
              onClick={handleRebuildBoundaries}
            >
              Đồng bộ Địa giới & H3
            </Button>
            <Button
              variant="secondary"
              icon={Send}
              loading={busyAction === 'outbox'}
              onClick={handleProcessOutbox}
            >
              Phát tán thay đổi ({dashboard?.queues.pending_outbox_events ?? 0})
            </Button>
            <Link className="inline-flex items-center gap-2 font-semibold underline" to="/admin/h3-pois">
              <Hexagon size={16} /> Quản lý POI theo ô H3
            </Link>
            <Button icon={Download} loading={busyAction === 'csv'} onClick={handleExportCsv}>
              Xuất CSV
            </Button>
          </>
        }
      />

      {dashboard && (
        <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            label="Địa điểm đang phát hành"
            value={dashboard.poi_counts.total_published}
            icon={MapPin}
            tone="brand"
            hint={`${dashboard.poi_counts.real_verified} đã xác minh, ${dashboard.poi_counts.simulated_or_demo} dữ liệu mô phỏng`}
          />
          <StatCard
            label="Độ phủ không gian (R9)"
            value={`${Math.round((covOverall?.coverage_ratio ?? 0) * 100)}%`}
            icon={Hexagon}
            tone="green"
            hint={`${covOverall?.valid_r9_cells ?? 0} / ${covOverall?.eligible_r9_cells ?? 0} ô hợp lệ (loại trừ ${covOverall?.excluded_r9_cells ?? 0} ô mặt nước)`}
          />
          <StatCard
            label="Tỷ lệ thiếu dữ liệu vận hành"
            value={`${Math.round(dashboard.missing_field_rates.missing_hours_rate * 100)}%`}
            icon={Activity}
            tone="amber"
            hint={`Thiếu giờ mở cửa: ${dashboard.missing_field_rates.missing_hours_count}, thiếu cổng vào: ${dashboard.missing_field_rates.missing_entrance_count}`}
          />
          <StatCard
            label="Hàng đợi kiểm duyệt"
            value={
              dashboard.queues.pending_poi_versions +
              dashboard.queues.pending_duplicate_candidates +
              dashboard.queues.open_mapops_tasks
            }
            icon={ShieldCheck}
            tone="violet"
            hint={`${dashboard.queues.pending_poi_versions} bản nháp, ${dashboard.queues.pending_duplicate_candidates} cặp nghi trùng, ${dashboard.queues.open_mapops_tasks} gói việc`}
          />
        </div>
      )}

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={tab}
          onChange={setTab}
          items={[
            { value: 'map', label: 'Bản đồ H3 & Địa giới', count: cells.length },
            { value: 'editor', label: 'Biên tập & Phát hành POI' },
            {
              value: 'duplicates',
              label: 'Lọc trùng xuyên biên',
              count: dashboard?.queues.pending_duplicate_candidates,
            },
            {
              value: 'tasks',
              label: 'Giao việc & Nhập gói dữ liệu',
              count: dashboard?.queues.open_mapops_tasks,
            },
            { value: 'analytics', label: 'Độ phủ, KPI & Đo kiểm' },
          ]}
        />
        {dashboard?.boundary_version && (
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <Badge tone="brand">Phiên bản danh mục: {dashboard.catalog_version}</Badge>
            <Badge tone="green">Địa giới: {dashboard.boundary_version}</Badge>
          </div>
        )}
      </div>

      {/* ---------------- TAB 1: INTERACTIVE H3 + BOUNDARY MAP ---------------- */}
      {tab === 'map' && (
        <Card className="overflow-hidden">
          <div className="flex flex-wrap items-center gap-4 border-b border-slate-100 bg-slate-50/70 px-5 py-3.5">
            <Select
              value={selectedWardId}
              onChange={(e) => setSelectedWardId(e.target.value)}
              className="w-52"
            >
              <option value="">Tất cả phường thí điểm</option>
              {activeWards.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name} ({w.code})
                </option>
              ))}
            </Select>

            <div className="flex items-center gap-2">
              <Toggle
                checked={autoZoomRes}
                onChange={setAutoZoomRes}
                label={`Tự đổi cấp H3 theo zoom (R${effectiveRes})`}
              />
              {!autoZoomRes && (
                <Select
                  value={String(manualRes)}
                  onChange={(e) => setManualRes(Number(e.target.value))}
                  className="w-28"
                >
                  <option value="8">Cấp R8</option>
                  <option value="9">Cấp R9</option>
                  <option value="10">Cấp R10</option>
                </Select>
              )}
            </div>

            <div className="ml-auto flex flex-wrap items-center gap-4">
              <Toggle checked={showBoundaries} onChange={setShowBoundaries} label="Ranh giới phường" />
              <Toggle checked={showH3Grid} onChange={setShowH3Grid} label="Lưới H3" />
              <Toggle checked={showPois} onChange={setShowPois} label="Điểm POI" />
              <Toggle checked={hideEmptyCells} onChange={setHideEmptyCells} label="Chỉ ô có POI" />
            </div>
          </div>

          <div className="relative h-[560px] w-full">
            <MapContainer center={SAIGON_CENTER} zoom={14} className="h-full w-full z-0">
              <GoongTileLayer styleKey="streets" />
              <MapZoomObserver onZoomChange={setMapZoom} />

              {showBoundaries &&
                boundaries?.features.map((feat, idx) => {
                  const color = WARD_COLORS[idx % WARD_COLORS.length]
                  const rings = geometryToOuterRings(feat.geometry)
                  return rings.map((positions, rIdx) => (
                    <Polygon
                      key={`ward-${feat.id}-${rIdx}`}
                      positions={positions}
                      pathOptions={{
                        color,
                        weight: 2.5,
                        fillColor: color,
                        fillOpacity: 0.06,
                        dashArray: '6 4',
                      }}
                    >
                      <Popup>
                        <div className="text-xs">
                          <p className="font-semibold text-slate-900">{feat.properties.name}</p>
                          <p className="text-slate-500">Mã hành chính: {feat.properties.code}</p>
                          <p className="text-slate-500">Phiên bản: {feat.properties.boundary_version}</p>
                        </div>
                      </Popup>
                    </Polygon>
                  ))
                })}

              {showH3Grid &&
                cells.map((cell) => {
                  const outerRing = cell.boundary_geojson.coordinates[0] ?? []
                  const positions = ringToLatLngs(outerRing)
                  const isBorder = cell.relation_type === 'border'
                  const hasPois = cell.published_poi_count > 0
                  const stroke = isBorder ? '#d97706' : '#059669'
                  const fill = hasPois ? (isBorder ? '#f59e0b' : '#10b981') : isBorder ? '#fef3c7' : '#d1fae5'
                  return (
                    <Polygon
                      key={cell.h3_cell}
                      positions={positions}
                      pathOptions={{
                        color: stroke,
                        weight: hasPois ? 2 : 1,
                        fillColor: fill,
                        fillOpacity: hasPois ? 0.34 : 0.12,
                      }}
                      eventHandlers={{
                        click: () => {
                          void inspectCell(cell.h3_cell)
                        },
                      }}
                    />
                  )
                })}

              {showPois &&
                pois.map((poi) => (
                  <CircleMarker
                    key={poi.id}
                    center={[poi.latitude, poi.longitude]}
                    radius={6}
                    pathOptions={{
                      color: '#ffffff',
                      weight: 1.5,
                      fillColor: poi.verification_status === 'verified' ? '#0f766e' : '#b4236b',
                      fillOpacity: 0.95,
                    }}
                  >
                    <Popup>
                      <div className="space-y-1 text-xs">
                        <p className="font-semibold text-slate-900">{poi.name}</p>
                        <p className="text-slate-500">{poi.address || 'Chưa có địa chỉ'}</p>
                        <p className="text-slate-500">
                          Mã phường: {poi.ward_code || '—'}, ô H3: {poi.h3_r9}
                        </p>
                        <button
                          type="button"
                          onClick={() => {
                            void startEditingPoi(poi)
                          }}
                          className="mt-1 font-semibold text-brand-600 hover:underline"
                        >
                          Biên tập & Xem tác động →
                        </button>
                      </div>
                    </Popup>
                  </CircleMarker>
                ))}
            </MapContainer>

            {/* Legend overlay */}
            <div className="pointer-events-auto absolute bottom-4 left-4 z-[400] rounded-xl border border-slate-200 bg-white p-3 text-xs shadow-pop ">
              <p className="mb-2 font-semibold text-slate-800">Chú giải, ô lục giác cấp {effectiveRes}</p>
              <div className="space-y-1.5 text-slate-600">
                <div className="flex items-center gap-2">
                  <span className="inline-block h-3 w-3 rounded-sm border border-emerald-600 bg-emerald-400/50" />
                  <span>Ô nằm trọn trong một phường</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="inline-block h-3 w-3 rounded-sm border border-amber-600 bg-amber-400/50" />
                  <span>Ô cắt ranh giới nhiều phường</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#0f766e]" />
                  <span>Địa điểm đã xác minh</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#b4236b]" />
                  <span>Địa điểm chưa xác minh</span>
                </div>
              </div>
            </div>
          </div>
        </Card>
      )}

      {/* ---------------- TAB 2: DIRECT EDITOR, IMPACT PREVIEW & PUBLISH ---------------- */}
      {tab === 'editor' && (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-4">
            <Card>
              <CardHeader
                title="Danh mục POI"
                description="Chọn địa điểm để sửa nháp hoặc tạo mới."
                actions={
                  <Button size="sm" icon={Plus} onClick={() => void startEditingPoi(null)}>
                    Tạo nháp mới
                  </Button>
                }
              />
              <div className="max-h-[540px] divide-y divide-slate-100 overflow-y-auto">
                {pois.map((poi) => (
                  <button
                    key={poi.id}
                    type="button"
                    onClick={() => void startEditingPoi(poi)}
                    className={`flex w-full items-start justify-between gap-2 px-4 py-3 text-left text-sm transition hover:bg-slate-50 ${
                      editingPoi?.id === poi.id ? 'bg-brand-50/60' : ''
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="truncate font-medium text-slate-900">{poi.name}</p>
                      <p className="truncate text-xs text-slate-500">
                        {poi.category}, Phường {poi.ward_code || '—'}, v{poi.published_version}
                      </p>
                    </div>
                    <StatusBadge status={poi.verification_status} />
                  </button>
                ))}
              </div>
            </Card>
          </div>

          <div className="space-y-6 lg:col-span-8">
            <Card>
              <CardHeader
                title={editingPoi ? (reviewVersion ? `Duyệt bản nháp v${reviewVersion} · ` : 'Biên tập · ') + editingPoi.name : 'Khởi tạo bản nháp POI mới'}
                description={
                  editingPoi
                    ? `Mã ổn định: ${editingPoi.stable_key || editingPoi.id}, phiên bản ${editingPoi.data_revision}, ô H3: ${editingPoi.h3_r9}`
                    : 'Bản nháp mới hoàn toàn tách biệt với API công khai cho tới khi được duyệt phát hành.'
                }
              />
              <div className="grid gap-4 p-5 sm:grid-cols-2">
                <Field label="Tên địa điểm" required>
                  <Input value={formName} onChange={(e) => setFormName(e.target.value)} />
                </Field>
                <Field label="Tên gọi khác / Bí danh (phân cách dấu phẩy)">
                  <Input
                    value={formAliases}
                    onChange={(e) => setFormAliases(e.target.value)}
                    placeholder="Ví dụ: Nhà thờ Hồng, Pink Church"
                  />
                </Field>
                <Field label="Phân loại" required>
                  <Input value={formCategory} onChange={(e) => setFormCategory(e.target.value)} />
                </Field>
                <Field label="Giờ hoạt động (Asia/Ho_Chi_Minh)">
                  <Input
                    value={formHours}
                    onChange={(e) => setFormHours(e.target.value)}
                    placeholder="Mo-Fr 08:00-11:30, 13:30-17:00; Sa-Su 08:00-21:00"
                  />
                </Field>
                <Field label="Vĩ độ (Latitude -90..90)" required>
                  <Input value={formLat} onChange={(e) => setFormLat(e.target.value)} />
                </Field>
                <Field label="Kinh độ (Longitude -180..180)" required>
                  <Input value={formLon} onChange={(e) => setFormLon(e.target.value)} />
                </Field>
                <Field label="Địa chỉ chuẩn hóa" className="sm:col-span-2">
                  <Input value={formAddress} onChange={(e) => setFormAddress(e.target.value)} />
                </Field>
                <Field label="Nguồn đối chứng (URL)" className="sm:col-span-2">
                  <Input
                    value={formSourceUrl}
                    onChange={(e) => setFormSourceUrl(e.target.value)}
                    placeholder="https://..."
                  />
                </Field>
                <Field label="Ghi chú kiểm duyệt / Lý do thay đổi" className="sm:col-span-2">
                  <Input value={formReason} onChange={(e) => setFormReason(e.target.value)} />
                </Field>
              </div>
              <div className="flex flex-wrap items-center justify-end gap-2 border-t border-slate-100 bg-slate-50/60 px-5 py-3.5">
                <Button
                  variant="secondary"
                  icon={Save}
                  loading={busyAction === 'draft'}
                  onClick={handleSaveDraft}
                >
                  Lưu bản nháp
                </Button>
                {editingPoi && (
                  <>
                    <Button
                      variant="secondary"
                      icon={Sparkles}
                      loading={busyAction === 'impact'}
                      onClick={handleImpactPreview}
                    >
                      Xem trước tác động
                    </Button>
                    <Button
                      variant="success"
                      icon={CheckCircle2}
                      loading={busyAction === 'publish'}
                      onClick={handlePublishPoi}
                    >
                      Phát hành chính thức
                    </Button>
                  </>
                )}
              </div>
            </Card>

            {draftPreview && (
              <Alert tone="brand" title="Đối chiếu không gian bản nháp vừa lưu">
                <p>
                  Dịch chuyển tọa độ: <strong>{String(draftPreview.coordinate_shift_m ?? 0)} m</strong>, ô H3 cũ:{' '}
                  <code>{String(draftPreview.old_h3_r9 ?? '—')}</code> → Ô H3 mới:{' '}
                  <code>{String(draftPreview.new_h3_r9 ?? '—')}</code>, Mã phường:{' '}
                  <strong>{String(draftPreview.new_ward_code ?? 'Ngoài vùng')}</strong>
                </p>
              </Alert>
            )}

            {impactPreview && (
              <Card>
                <CardHeader
                  title="Đánh giá tác động định tuyến & lịch trình phụ thuộc"
                  description="Kiểm tra chênh lệch ETA trên mạng lưới đường đi và các kế hoạch/booking bị ảnh hưởng trước khi phát hành."
                />
                <div className="grid gap-4 p-5 sm:grid-cols-3 text-sm">
                  <div className="rounded-lg border border-slate-200 p-3.5">
                    <p className="text-xs text-slate-500">Dịch chuyển vị trí & Ô H3</p>
                    <p className="mt-1 text-lg font-semibold text-slate-900">
                      {impactPreview.spatial_shift.shift_meters} m
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      {impactPreview.spatial_shift.cell_changed ? 'Đổi sang ô H3 mới' : 'Giữ nguyên ô H3'}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3.5">
                    <p className="text-xs text-slate-500">Chênh lệch thời gian di chuyển (ETA)</p>
                    <p className="mt-1 text-lg font-semibold text-slate-900">
                      {impactPreview.routing_eta_preview.eta_delta_sec !== null
                        ? `${impactPreview.routing_eta_preview.eta_delta_sec >= 0 ? '+' : ''}${impactPreview.routing_eta_preview.eta_delta_sec} giây`
                        : 'Không đổi / Chưa tính được'}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Trạng thái định tuyến: {impactPreview.routing_eta_preview.after_status}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3.5">
                    <p className="text-xs text-slate-500">Lịch trình & Booking phụ thuộc</p>
                    <p className="mt-1 text-lg font-semibold text-slate-900">
                      {impactPreview.dependents.dependent_itinerary_count} lịch trình
                    </p>
                    <p className="mt-1 text-xs text-emerald-700">
                      {impactPreview.dependents.confirmed_booking_count} booking đã xác nhận (được bảo toàn)
                    </p>
                  </div>
                </div>
              </Card>
            )}

            {editingPoi && (
              <Card>
                <CardHeader
                  title="Cổng ra vào & Điểm đón trả khách"
                  description="Tách biệt tọa độ cổng tiếp cận với tâm đại diện của địa điểm để định tuyến chính xác."
                />
                <div className="p-5 space-y-4">
                  {editingPoi.entrances.length === 0 ? (
                    <p className="text-sm text-slate-500">Địa điểm này chưa khai báo cổng tiếp cận riêng.</p>
                  ) : (
                    <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                      {editingPoi.entrances.map((ent) => (
                        <div key={ent.id} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
                          <div>
                            <span className="font-medium text-slate-900">{ent.label}</span>{' '}
                            <Badge tone={ent.is_primary ? 'green' : 'gray'}>{ent.access_type}</Badge>
                            <p className="text-xs text-slate-500">
                              ({ent.latitude.toFixed(6)}, {ent.longitude.toFixed(6)})
                            </p>
                          </div>
                          <Button
                            size="sm"
                            variant="ghost"
                            icon={Trash2}
                            loading={busyAction === `del-ent-${ent.id}`}
                            onClick={() => void handleDeleteEntrance(ent.id)}
                          >
                            Ẩn cổng
                          </Button>
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="grid gap-3 sm:grid-cols-4">
                    <Input value={entLabel} onChange={(e) => setEntLabel(e.target.value)} placeholder="Tên cổng" />
                    <Select value={entType} onChange={(e) => setEntType(e.target.value as typeof entType)}>
                      <option value="main">Cổng chính</option>
                      <option value="pedestrian">Lối đi bộ</option>
                      <option value="dropoff">Điểm dừng xe</option>
                      <option value="wheelchair">Lối xe lăn</option>
                      <option value="ticket_gate">Cổng soát vé</option>
                    </Select>
                    <Input value={entLat} onChange={(e) => setEntLat(e.target.value)} placeholder="Vĩ độ cổng" />
                    <Input value={entLon} onChange={(e) => setEntLon(e.target.value)} placeholder="Kinh độ cổng" />
                  </div>
                  <div className="flex justify-end">
                    <Button
                      size="sm"
                      variant="secondary"
                      icon={Plus}
                      loading={busyAction === 'add-ent'}
                      onClick={handleAddEntrance}
                    >
                      Thêm cổng vào
                    </Button>
                  </div>
                </div>
              </Card>
            )}

            {editingPoi && versions.length > 0 && (
              <Card>
                <CardHeader
                  title="Lịch sử phiên bản & Hoàn tác an toàn"
                  description="Hoàn tác sẽ tạo một phiên bản phát hành mới thay vì ghi đè lịch sử."
                />
                <div className="p-5 space-y-3">
                  <Input
                    value={rollbackReason}
                    onChange={(e) => setRollbackReason(e.target.value)}
                    placeholder="Nhập lý do hoàn tác trước khi bấm khôi phục phiên bản cũ…"
                  />
                  <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                    {versions.map((ver) => (
                      <div key={ver.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-semibold text-slate-900">Phiên bản v{ver.version_number}</span>
                            <StatusBadge status={ver.status} />
                            <span className="text-xs text-slate-400">{ver.catalog_version}</span>
                          </div>
                          <p className="mt-0.5 text-xs text-slate-500">{ver.reason || '—'}</p>
                        </div>
                        {ver.status !== 'published' && (
                          <Button
                            size="sm"
                            variant="secondary"
                            icon={RotateCcw}
                            loading={busyAction === `rollback-${ver.version_number}`}
                            onClick={() => void handleRollbackVersion(ver.version_number)}
                          >
                            Khôi phục bản này
                          </Button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              </Card>
            )}
          </div>
        </div>
      )}

      {/* ---------------- TAB 3: CROSS-BORDER DUPLICATE QUEUE ---------------- */}
      {tab === 'duplicates' && (
        <div className="space-y-5">
          <Card className="p-4">
            <div className="flex flex-wrap items-center gap-3">
              <div className="flex items-center gap-2">
                <span className="text-sm text-slate-600">Bán kính quét lân cận (m):</span>
                <Input value={scanRadius} onChange={(e) => setScanRadius(e.target.value)} className="w-24" />
              </div>
              <Button
                icon={GitCompare}
                loading={busyAction === 'scan-dup'}
                onClick={handleScanDuplicates}
              >
                Quét cặp nghi trùng trên lưới H3
              </Button>
              <div className="ml-auto">
                <Toggle
                  checked={crossBorderOnly}
                  onChange={setCrossBorderOnly}
                  label="Chỉ hiện cặp nằm khác ranh giới phường"
                />
              </div>
            </div>
          </Card>

          {duplicates.length === 0 ? (
            <Card>
              <EmptyState
                icon={GitCompare}
                title="Chưa có cặp địa điểm nghi trùng nào"
                description="Bấm quét trên lưới H3 k-ring để tìm các bản ghi trùng tên hoặc tọa độ kể cả khi nằm hai bên ranh giới phường."
              />
            </Card>
          ) : (
            <div className="space-y-4">
              {duplicates.map((cand) => {
                const [clsLabel, clsTone] = CLASSIFICATION_LABELS[cand.classification]
                return (
                  <Card key={cand.id} className="p-5">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone={clsTone}>{clsLabel}</Badge>
                        <Badge tone="gray">Điểm tương đồng: {(cand.score * 100).toFixed(1)}%</Badge>
                        <Badge tone="gray">Khoảng cách: {cand.distance_m} m</Badge>
                        {cand.cross_border && <Badge tone="amber">Xuyên biên giới phường</Badge>}
                        <StatusBadge status={cand.status} />
                      </div>
                    </div>

                    <div className="grid gap-4 md:grid-cols-2">
                      <div className="rounded-lg border border-slate-200 p-3.5 text-sm">
                        <p className="font-semibold text-slate-900">A: {cand.poi_a.name}</p>
                        <p className="mt-1 text-xs text-slate-500">
                          Loại: {cand.poi_a.category}, Phường: {cand.poi_a.ward_code || '—'}
                        </p>
                        <p className="mt-0.5 text-xs text-slate-500">Địa chỉ: {cand.poi_a.address || '—'}</p>
                        <p className="mt-0.5 text-xs text-slate-400">Ô H3: {cand.poi_a.h3_r9}</p>
                      </div>
                      <div className="rounded-lg border border-slate-200 p-3.5 text-sm">
                        <p className="font-semibold text-slate-900">B: {cand.poi_b.name}</p>
                        <p className="mt-1 text-xs text-slate-500">
                          Loại: {cand.poi_b.category}, Phường: {cand.poi_b.ward_code || '—'}
                        </p>
                        <p className="mt-0.5 text-xs text-slate-500">Địa chỉ: {cand.poi_b.address || '—'}</p>
                        <p className="mt-0.5 text-xs text-slate-400">Ô H3: {cand.poi_b.h3_r9}</p>
                      </div>
                    </div>

                    {cand.status === 'pending' && (
                      <div className="mt-4 flex flex-wrap justify-end gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          loading={busyAction === `dup-${cand.id}`}
                          onClick={() => void handleDuplicateDecision(cand.id, 'keep_both')}
                        >
                          Giữ riêng cả hai
                        </Button>
                        <Button
                          size="sm"
                          variant="primary"
                          loading={busyAction === `dup-${cand.id}`}
                          onClick={() => void handleDuplicateDecision(cand.id, 'merge', cand.poi_a.id)}
                        >
                          Gộp vào A (giữ lịch sử & booking)
                        </Button>
                        <Button
                          size="sm"
                          variant="primary"
                          loading={busyAction === `dup-${cand.id}`}
                          onClick={() => void handleDuplicateDecision(cand.id, 'merge', cand.poi_b.id)}
                        >
                          Gộp vào B (giữ lịch sử & booking)
                        </Button>
                      </div>
                    )}
                  </Card>
                )
              })}
            </div>
          )}
        </div>
      )}

      {/* ---------------- TAB 4: TERRITORY TASKS & STAGING IMPORT ---------------- */}
      {tab === 'tasks' && (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-6">
            <Card>
              <CardHeader
                title="Phân công rà soát theo cụm ô H3 & Phường"
                description="Hệ thống tự động tính điểm ưu tiên ẩn danh và chặn giao trùng ô H3 đang mở."
              />
              <div className="space-y-4 p-5">
                <Field label="Tiêu đề gói công việc" required>
                  <Input
                    value={taskTitle}
                    onChange={(e) => setTaskTitle(e.target.value)}
                    placeholder="Ví dụ: Khảo sát cổng vào & giờ mở cửa trục Bến Bạch Đằng"
                  />
                </Field>
                <Field label="Danh sách mã ô H3 (cách nhau bằng dấu phẩy hoặc khoảng trắng)" required>
                  <Input
                    value={taskCellsInput}
                    onChange={(e) => setTaskCellsInput(e.target.value)}
                    placeholder={cells[0]?.h3_cell ?? 'Nhập mã ô 15 ký tự hex'}
                  />
                </Field>
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field label="Giới hạn theo phường (tùy chọn)">
                    <Select value={taskWardId} onChange={(e) => setTaskWardId(e.target.value)}>
                      <option value="">Cụm ô toàn khu vực</option>
                      {activeWards.map((w) => (
                        <option key={w.id} value={w.id}>
                          {w.name}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Quy tắc sở hữu ô cắt biên">
                    <Select
                      value={taskBorderRule}
                      onChange={(e) => setTaskBorderRule(e.target.value as typeof taskBorderRule)}
                    >
                      <option value="dominant_overlap">Phường có diện tích chồng lấn lớn nhất</option>
                      <option value="explicit_intersection">Tách riêng phần giao cắt từng phường</option>
                      <option value="primary_ward">Theo phường quản lý chính</option>
                    </Select>
                  </Field>
                </div>
                <div className="flex justify-end">
                  <Button
                    icon={ClipboardList}
                    loading={busyAction === 'create-task'}
                    onClick={handleCreateTask}
                  >
                    Tạo gói công việc
                  </Button>
                </div>
              </div>
            </Card>

            <Card>
              <CardHeader title="Danh sách gói công việc địa bàn" />
              {tasks.length === 0 ? (
                <EmptyState icon={ClipboardList} title="Chưa có gói phân công nào" />
              ) : (
                <div className="divide-y divide-slate-100">
                  {tasks.map((task) => (
                    <div key={task.id} className="p-4 text-sm space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="font-semibold text-slate-900">{task.title}</p>
                          <p className="text-xs text-slate-500">
                            {task.h3_cells.length} ô H3, ưu tiên: <strong>{task.priority}</strong>, quy tắc biên:{' '}
                            {task.border_rule}
                          </p>
                        </div>
                        <StatusBadge status={task.status} />
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {task.status === 'open' && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => void handleAdvanceTask(task, 'in_progress')}
                          >
                            Bắt đầu thực hiện
                          </Button>
                        )}
                        {task.status === 'in_progress' && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => void handleAdvanceTask(task, 'in_review')}
                          >
                            Gửi nghiệm thu
                          </Button>
                        )}
                        {task.status === 'in_review' && (
                          <Button
                            size="sm"
                            variant="success"
                            onClick={() => void handleAdvanceTask(task, 'completed')}
                          >
                            Hoàn tất
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <div className="space-y-6 lg:col-span-6">
            <Card>
              <CardHeader
                title="Nạp gói dữ liệu vào vùng đệm kiểm định (Staging)"
                description="Tự động chuẩn hóa, kiểm tra lỗi tọa độ/giá âm, chống nhân đôi khi nạp lại và đối chiếu khác biệt với danh mục hiện có."
              />
              <div className="space-y-4 p-5">
                <Field label="Định danh nguồn dữ liệu" required>
                  <Input value={importSource} onChange={(e) => setImportSource(e.target.value)} />
                </Field>
                <Field label="Danh sách bản ghi JSON" required>
                  <Textarea
                    value={importJsonText}
                    onChange={(e) => setImportJsonText(e.target.value)}
                    className="font-mono text-xs min-h-[220px]"
                  />
                </Field>
                <div className="flex justify-end">
                  <Button
                    icon={Upload}
                    loading={busyAction === 'import-pkg'}
                    onClick={handleImportPackage}
                  >
                    Nạp & Kiểm định gói dữ liệu
                  </Button>
                </div>
                {importResult && (
                  <Alert tone="green" title="Kết quả nạp vùng đệm kiểm định">
                    <pre className="mt-1 max-h-56 overflow-auto text-xs">
                      {JSON.stringify(importResult.quality_summary, null, 2)}
                    </pre>
                  </Alert>
                )}
              </div>
            </Card>
          </div>
        </div>
      )}

      {/* ---------------- TAB 5: SPATIAL COVERAGE, KPI & BENCHMARK ---------------- */}
      {tab === 'analytics' && (
        <div className="space-y-6">
          <Card className="overflow-hidden">
            <CardHeader
              title="Độ phủ không gian theo Phường thí điểm"
              description={dashboard?.spatial_coverage.denominator_definition}
            />
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-5 py-3 text-left font-medium">Mã phường</th>
                    <th className="px-5 py-3 text-left font-medium">Tên đơn vị hành chính</th>
                    <th className="px-5 py-3 text-right font-medium">Ô R9 có POI hợp lệ</th>
                    <th className="px-5 py-3 text-right font-medium">Mẫu số ô R9 đủ điều kiện</th>
                    <th className="px-5 py-3 text-right font-medium">Ô loại trừ (sông/kênh)</th>
                    <th className="px-5 py-3 text-right font-medium">Tỷ lệ bao phủ</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {dashboard?.spatial_coverage.units.map((u) => (
                    <tr key={u.admin_unit_id}>
                      <td className="px-5 py-3 font-mono text-xs text-slate-600">{u.ward_code}</td>
                      <td className="px-5 py-3 font-medium text-slate-900">{u.ward_name}</td>
                      <td className="px-5 py-3 text-right">{u.valid_r9_cells}</td>
                      <td className="px-5 py-3 text-right">{u.eligible_r9_cells}</td>
                      <td className="px-5 py-3 text-right text-slate-500">{u.excluded_r9_cells}</td>
                      <td className="px-5 py-3 text-right font-semibold text-emerald-700">
                        {(u.coverage_ratio * 100).toFixed(1)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card className="overflow-hidden">
              <CardHeader
                title={`Bảng tổng hợp KPI đóng góp dữ liệu (${kpiReport?.period_key ?? '2026-12'})`}
                description="Mỗi POI được duyệt và mỗi ô R9 mở phủ mới chỉ được tính duy nhất một lần (chống đếm trùng khi sửa lặp hoặc ô cắt biên)."
              />
              {!kpiReport || kpiReport.leaderboard.length === 0 ? (
                <EmptyState icon={Layers} title="Chưa có dữ liệu KPI trong kỳ" />
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-sm">
                    <thead className="table-head">
                      <tr>
                        <th className="px-4 py-3 text-left font-medium">Người đóng góp / Nguồn</th>
                        <th className="px-4 py-3 text-right font-medium">POI đạt chuẩn</th>
                        <th className="px-4 py-3 text-right font-medium">Điểm CL TB</th>
                        <th className="px-4 py-3 text-right font-medium">Ô R9 phủ mới</th>
                        <th className="px-4 py-3 text-right font-medium">Điểm KPI</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {kpiReport.leaderboard.map((row) => (
                        <tr key={row.actor_id}>
                          <td className="px-4 py-3 font-medium text-slate-900">{row.actor_id}</td>
                          <td className="px-4 py-3 text-right">{row.approved_pois_count}</td>
                          <td className="px-4 py-3 text-right">{row.avg_quality_score}</td>
                          <td className="px-4 py-3 text-right">{row.new_covered_cells_count}</td>
                          <td className="px-4 py-3 text-right font-semibold text-brand-700">{row.kpi_score}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card>
              <CardHeader
                title="Đo kiểm thực nghiệm Truy vấn Lai (Ablation & Recall)"
                description="So sánh trực tiếp quét toàn bộ đa giác, lọc H3 đơn cấp và lọc H3 lai Core/Border."
                actions={
                  <Button
                    size="sm"
                    variant="secondary"
                    icon={History}
                    loading={busyAction === 'benchmark'}
                    onClick={handleRunBenchmark}
                  >
                    Chạy đo kiểm trực tiếp
                  </Button>
                }
              />
              <div className="p-5">
                {!benchmarkReport ? (
                  <p className="text-sm text-slate-500">
                    Bấm "Chạy đo kiểm trực tiếp" để đo độ trễ p50/p95 và kiểm chứng độ khớp tập kết quả (Recall = 100%) trên dữ liệu hiện tại.
                  </p>
                ) : (
                  <pre className="max-h-72 overflow-auto rounded-lg bg-slate-900 p-4 text-xs text-emerald-300">
                    {JSON.stringify(benchmarkReport, null, 2)}
                  </pre>
                )}
              </div>
            </Card>
          </div>
        </div>
      )}

      {/* ---------------- H3 CELL INSPECTION DRAWER ---------------- */}
      <Drawer
        open={cellLoading || selectedCell !== null}
        onClose={() => setSelectedCell(null)}
        title={selectedCell ? `Ô lục giác H3 ${selectedCell.cell.h3_cell}` : 'Đang tải thông tin ô H3…'}
        subtitle={
          selectedCell
            ? `Cấp độ phân giải R${selectedCell.cell.resolution}, tâm ô: (${selectedCell.cell.center_lat.toFixed(5)}, ${selectedCell.cell.center_lon.toFixed(5)})`
            : undefined
        }
        footer={
          selectedCell && (
            <Button
              variant="secondary"
              onClick={() => {
                setTaskCellsInput(selectedCell.cell.h3_cell)
                setSelectedCell(null)
                setTab('tasks')
              }}
            >
              Giao việc rà soát ô này
            </Button>
          )
        }
      >
        {cellLoading || !selectedCell ? (
          <Spinner />
        ) : (
          <div className="space-y-5 text-sm">
            <div className="flex flex-wrap gap-2">
              <Badge tone={selectedCell.cell.relation_type === 'border' ? 'amber' : 'green'}>
                {selectedCell.cell.relation_type === 'border'
                  ? 'Ô Border (cắt ranh giới hành chính)'
                  : selectedCell.cell.relation_type === 'core'
                    ? 'Ô Core (nằm trọn trong phường)'
                    : 'Chưa gắn chỉ mục địa giới'}
              </Badge>
              <Badge tone="brand">{selectedCell.cell.published_poi_count} POI công khai</Badge>
              <Badge tone="gray">Thiếu giờ: {selectedCell.cell.missing_hours_count}</Badge>
              <Badge tone="gray">Thiếu cổng: {selectedCell.cell.missing_entrance_count}</Badge>
            </div>

            <div>
              <h4 className="mb-2 font-semibold text-slate-900">Đơn vị hành chính giao cắt với ô H3</h4>
              {selectedCell.cell.admin_units.length === 0 ? (
                <p className="text-xs text-slate-500">Ô này nằm ngoài ranh giới phường thí điểm hiện hành.</p>
              ) : (
                <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                  {selectedCell.cell.admin_units.map((u) => (
                    <div key={u.admin_unit_id} className="flex items-center justify-between px-3.5 py-2.5 text-xs">
                      <div>
                        <span className="font-semibold text-slate-800">{u.name}</span>{' '}
                        <span className="font-mono text-slate-500">({u.code})</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge tone={u.relation_type === 'border' ? 'amber' : 'green'}>{u.relation_type}</Badge>
                        <span className="text-slate-600">{Math.round(u.overlap_ratio * 100)}% diện tích ô</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h4 className="mb-2 font-semibold text-slate-900">
                Địa điểm nằm trong ô ({selectedCell.pois.length})
              </h4>
              {selectedCell.pois.length === 0 ? (
                <p className="text-xs text-slate-500">Chưa có địa điểm công khai nào trong ô này.</p>
              ) : (
                <div className="space-y-2.5">
                  {selectedCell.pois.map((poi) => (
                    <div key={poi.id} className="rounded-lg border border-slate-200 p-3">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="font-semibold text-slate-900">{poi.name}</p>
                          <p className="text-xs text-slate-500">
                            {poi.category}, phường chính thức (theo tọa độ POI):{' '}
                            <strong>{poi.ward_code || '—'}</strong>
                          </p>
                          <p className="text-xs text-slate-400">
                            Tọa độ POI: ({poi.latitude.toFixed(6)}, {poi.longitude.toFixed(6)})
                          </p>
                        </div>
                        <Button size="sm" variant="secondary" onClick={() => void startEditingPoi(poi)}>
                          Biên tập
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Drawer>
    </>
  )
}
