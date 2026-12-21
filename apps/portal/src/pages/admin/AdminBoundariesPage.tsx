import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CircleMarker, GeoJSON as LeafletGeoJSON, MapContainer, Popup, TileLayer, useMapEvents } from 'react-leaflet'
import type { GeoJsonObject } from 'geojson'
import 'leaflet/dist/leaflet.css'
import {
  AlertTriangle, CheckCircle2, ClipboardList, Database, Eye, GitCompare, Hexagon, Layers, MapPinned, Search, Send,
} from 'lucide-react'
import {
  Alert, Badge, Button, Card, CardHeader, EmptyState, Input, PageHeader, Select, Spinner, Tabs, Toggle, useToast,
} from '../../components/ui'
import { errorMessage } from '../../lib/api'
import {
  adminMapOpsApi,
  type AdminUnitTreeNode,
  type BoundaryImpactPreview,
  type BoundaryIssueItem,
  type BoundaryManifestItem,
  type BoundaryPolygonItem,
  type H3CellDetailResponse,
  type H3OverlayFeature,
  type PoiAssignmentItem,
} from '../../lib/adminMapOps'

type TabKey = 'boundaries' | 'h3_overlay'

function zoomToH3Res(zoom: number): number {
  if (zoom < 12) return 7
  if (zoom < 14) return 8
  if (zoom < 16) return 9
  if (zoom < 17.5) return 10
  return 11
}

function ZoomListener({ onZoomChange }: { onZoomChange: (zoom: number) => void }) {
  useMapEvents({
    zoomend(ev) {
      onZoomChange(ev.target.getZoom())
    },
  })
  return null
}

function statusBadgeTone(status: string): 'green' | 'amber' | 'red' | 'gray' | 'brand' {
  if (status === 'published' || status === 'assigned' || status === 'active') return 'green'
  if (status === 'ambiguous' || status === 'draft' || status === 'validated') return 'amber'
  if (status === 'invalid' || status === 'error') return 'red'
  if (status === 'historical' || status === 'archived') return 'brand'
  return 'gray'
}

export function AdminBoundariesPage() {
  const toast = useToast()
  const navigate = useNavigate()
  const [tab, setTab] = useState<TabKey>('boundaries')
  const [manifests, setManifests] = useState<BoundaryManifestItem[] | null>(null)
  const [version, setVersion] = useState('')
  const [baselineVersion, setBaselineVersion] = useState('')
  const [search, setSearch] = useState('')
  const [tree, setTree] = useState<AdminUnitTreeNode[]>([])
  const [targetPolygons, setTargetPolygons] = useState<BoundaryPolygonItem[]>([])
  const [baselinePolygons, setBaselinePolygons] = useState<BoundaryPolygonItem[]>([])
  const [issues, setIssues] = useState<BoundaryIssueItem[]>([])
  const [preview, setPreview] = useState<BoundaryImpactPreview | null>(null)
  const [showTargetLayer, setShowTargetLayer] = useState(true)
  const [showBaselineLayer, setShowBaselineLayer] = useState(true)

  // H3 Overlay state (M1-50)
  const [showPolygons, setShowPolygons] = useState(true)
  const [showHexes, setShowHexes] = useState(true)
  const [showPois, setShowPois] = useState(true)
  const [hexFilter, setHexFilter] = useState<'all' | 'core' | 'border'>('all')
  const [resMode, setResMode] = useState<'auto' | '7' | '8' | '9' | '10'>('auto')
  const [mapZoom, setMapZoom] = useState(14.5)
  const [overlayFeatures, setOverlayFeatures] = useState<H3OverlayFeature[]>([])
  const [overlayRes, setOverlayRes] = useState(9)
  const [pois, setPois] = useState<PoiAssignmentItem[]>([])
  const [selectedCell, setSelectedCell] = useState<H3CellDetailResponse | null>(null)

  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')

  const activeRes = resMode === 'auto' ? zoomToH3Res(mapZoom) : Number(resMode)
  const activeManifest = useMemo(() => manifests?.find((m) => m.version === version) ?? null, [manifests, version])

  const loadManifests = useCallback(async () => {
    try {
      const rows = await adminMapOpsApi.manifests()
      setManifests(rows)
      if (rows.length && !version) {
        const pub = rows.find((r) => r.status === 'published') ?? rows[0]
        setVersion(pub.version)
        const alt = rows.find((r) => r.version !== pub.version)
        if (alt) setBaselineVersion(alt.version)
      }
    } catch (err) {
      setError(errorMessage(err))
      setManifests([])
    }
  }, [version])

  useEffect(() => {
    void loadManifests()
  }, [loadManifests])

  const loadVersionData = useCallback(async () => {
    if (!version) return
    setError('')
    try {
      const [treeRes, polyRes, issueRes, assignRes] = await Promise.all([
        adminMapOpsApi.unitsTree(version, search),
        adminMapOpsApi.polygons(version, true),
        adminMapOpsApi.issues(version, 'open'),
        adminMapOpsApi.assignments(version),
      ])
      setTree(treeRes.items)
      setTargetPolygons(polyRes)
      setIssues(issueRes)
      setPois(assignRes)
    } catch (err) {
      setError(errorMessage(err))
    }
  }, [version, search])

  useEffect(() => {
    void loadVersionData()
  }, [loadVersionData])

  useEffect(() => {
    if (!baselineVersion) {
      setBaselinePolygons([])
      return
    }
    adminMapOpsApi.polygons(baselineVersion, true).then(setBaselinePolygons).catch(() => setBaselinePolygons([]))
  }, [baselineVersion])

  useEffect(() => {
    if (tab !== 'h3_overlay' || !version || !showHexes) return
    adminMapOpsApi
      .h3Overlay({
        version,
        res: activeRes,
        ...(hexFilter !== 'all' ? { intersection_type: hexFilter } : {}),
      })
      .then((res) => {
        setOverlayFeatures(res.feature_collection.features)
        setOverlayRes(res.res)
      })
      .catch((err) => toast.error(errorMessage(err)))
  }, [tab, version, activeRes, hexFilter, showHexes, toast])

  async function handleSeedPilot() {
    setBusy('pilot')
    try {
      await adminMapOpsApi.loadPilot(true)
      toast.success('Đã nạp Pilot 4 phường (2025.07) + Lịch sử Quận 1 (2016.01) & rebuild H3.')
      setVersion('')
      await loadManifests()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handlePreviewImpact() {
    if (!version) return
    setBusy('preview')
    try {
      const data = await adminMapOpsApi.previewImpact(version, baselineVersion || undefined)
      setPreview(data)
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handlePublish() {
    if (!version) return
    setBusy('publish')
    try {
      await adminMapOpsApi.publishManifest(version, [8, 9])
      toast.success(`Đã publish địa giới phiên bản ${version} & rebuild H3.`)
      setPreview(null)
      await loadManifests()
      await loadVersionData()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleResolveIssue(issueId: string, status: 'resolved' | 'ignored') {
    setBusy(issueId)
    try {
      await adminMapOpsApi.resolveIssue(issueId, status, 'Đã rà soát trên Portal MapOps')
      toast.success('Đã cập nhật trạng thái lỗi hình học.')
      await loadVersionData()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleInspectCell(cell: string) {
    if (!version) return
    try {
      const detail = await adminMapOpsApi.h3CellDetail(cell, version)
      setSelectedCell(detail)
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  if (manifests === null) return <Spinner />

  return (
    <div className="space-y-6">
      <PageHeader
        title="Địa giới hành chính & Overlay H3 (MapOps)"
        description="Quản trị cây đơn vị hành chính theo phiên bản, đối chiếu polygon cũ/mới, xem trước tác động POI và thanh tra ô H3 lõi/biên."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" icon={Database} loading={busy === 'pilot'} onClick={() => void handleSeedPilot()}>
              Nạp dữ liệu Pilot (2016 & 2025)
            </Button>
            {version && (
              <>
                <Button variant="secondary" icon={GitCompare} loading={busy === 'preview'} onClick={() => void handlePreviewImpact()}>
                  Xem trước tác động
                </Button>
                <Button
                  icon={Send}
                  loading={busy === 'publish'}
                  disabled={!version || activeManifest?.status === 'published' || issues.some((i) => i.severity === 'error')}
                  onClick={() => void handlePublish()}
                >
                  {activeManifest?.status === 'published' ? 'Đang Publish' : 'Publish phiên bản'}
                </Button>
              </>
            )}
          </div>
        }
      />

      {error && <Alert tone="red">{error}</Alert>}

      {manifests.length === 0 ? (
        <Card>
          <EmptyState
            icon={MapPinned}
            title="Chưa có dữ liệu địa giới hành chính"
            description="Nạp bộ Pilot 4 phường TP.HCM (2025.07 2 cấp) và lịch sử Quận 1 (2016.01 3 cấp) hoặc import từ API để bắt đầu."
            action={<Button icon={Database} loading={busy === 'pilot'} onClick={() => void handleSeedPilot()}>Nạp dữ liệu Pilot</Button>}
          />
        </Card>
      ) : (
        <>
          <Card className="p-4">
            <div className="flex flex-wrap items-center gap-4">
              <div className="min-w-[200px]">
                <label className="mb-1 block text-xs font-medium text-slate-500">Phiên bản mục tiêu</label>
                <Select value={version} onChange={(e) => { setVersion(e.target.value); setPreview(null); setSelectedCell(null) }}>
                  {manifests.map((m) => (
                    <option key={m.version} value={m.version}>{m.version} ({m.status})</option>
                  ))}
                </Select>
              </div>
              <div className="min-w-[200px]">
                <label className="mb-1 block text-xs font-medium text-slate-500">Phiên bản đối chiếu (Cũ)</label>
                <Select value={baselineVersion} onChange={(e) => { setBaselineVersion(e.target.value); setPreview(null) }}>
                  <option value="">Không đối chiếu</option>
                  {manifests.filter((m) => m.version !== version).map((m) => (
                    <option key={m.version} value={m.version}>{m.version} ({m.status})</option>
                  ))}
                </Select>
              </div>
              {activeManifest && (
                <div className="ml-auto flex flex-wrap items-center gap-2 text-xs text-slate-600">
                  <Badge tone={statusBadgeTone(activeManifest.status)} dot>{activeManifest.status}</Badge>
                  <span>CRS: <code>{activeManifest.crs}</code></span>
                  <span>Nguồn: {activeManifest.source_name}</span>
                  <span>Lỗi hình học mở: <strong className={issues.length ? 'text-rose-600' : 'text-emerald-700'}>{issues.length}</strong></span>
                </div>
              )}
            </div>
          </Card>

          <Tabs
            value={tab}
            onChange={setTab}
            items={[
              { value: 'boundaries', label: 'Cây địa bàn & So sánh Polygon (M1-49)' },
              { value: 'h3_overlay', label: 'Bản đồ Overlay H3 Core/Border (M1-50)', count: overlayFeatures.length || undefined },
            ]}
          />

          {tab === 'boundaries' ? (
            <div className="grid gap-6 lg:grid-cols-[360px_minmax(0,1fr)]">
              <Card className="overflow-hidden">
                <CardHeader title="Cây đơn vị hành chính" description="Mã đơn vị lưu dạng text giữ nguyên số 0 đầu." />
                <div className="border-b border-slate-100 p-4">
                  <div className="relative">
                    <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Tìm mã (07902) hoặc tên…" className="pl-9" />
                  </div>
                </div>
                <div className="max-h-[540px] overflow-y-auto p-4">
                  {tree.length === 0 ? (
                    <p className="text-sm text-slate-500">Không có đơn vị khớp từ khóa.</p>
                  ) : (
                    <div className="space-y-2">
                      {tree.map((node) => <UnitBranch key={node.id} node={node} depth={0} />)}
                    </div>
                  )}
                </div>
              </Card>

              <div className="space-y-6">
                <Card className="overflow-hidden">
                  <CardHeader
                    title="Xem & So sánh Polygon địa giới"
                    description="Xanh dương: phiên bản mục tiêu · Nét đứt cam: phiên bản đối chiếu cũ."
                    actions={
                      <div className="flex flex-wrap gap-3">
                        <Toggle checked={showTargetLayer} onChange={setShowTargetLayer} label={`Mới (${version})`} />
                        {baselineVersion && (
                          <Toggle checked={showBaselineLayer} onChange={setShowBaselineLayer} label={`Cũ (${baselineVersion})`} />
                        )}
                      </div>
                    }
                  />
                  <div className="h-[380px] w-full">
                    <MapContainer center={[10.778, 106.699]} zoom={14} scrollWheelZoom style={{ height: '100%', width: '100%' }}>
                      <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                      {showBaselineLayer && baselinePolygons.filter((p) => p.is_valid_geom).map((poly) => (
                        <LeafletGeoJSON
                          key={`base-${poly.id}-${baselineVersion}`}
                          data={poly.geometry as unknown as GeoJsonObject}
                          style={{ color: '#ea580c', weight: 2, dashArray: '6 4', fillOpacity: 0.06 }}
                        >
                          <Popup><strong>[Cũ {poly.version}] {poly.unit_name}</strong><br />Mã: {poly.unit_code}</Popup>
                        </LeafletGeoJSON>
                      ))}
                      {showTargetLayer && targetPolygons.filter((p) => p.is_valid_geom).map((poly) => (
                        <LeafletGeoJSON
                          key={`tgt-${poly.id}-${version}`}
                          data={poly.geometry as unknown as GeoJsonObject}
                          style={{ color: '#2563eb', weight: 2.5, fillColor: '#3b82f6', fillOpacity: 0.14 }}
                        >
                          <Popup>
                            <strong>{poly.unit_name}</strong><br />
                            Mã: <code>{poly.unit_code}</code> · {poly.level}<br />
                            Diện tích ước tính: {poly.area_sqkm ?? '—'} km²
                          </Popup>
                        </LeafletGeoJSON>
                      ))}
                    </MapContainer>
                  </div>
                </Card>

                {preview && (
                  <Card>
                    <CardHeader
                      title={`Xem trước tác động trước Publish (${preview.target_version})`}
                      description={`Đối chiếu ${preview.baseline_version || 'trạng thái hiện hành'} · ${preview.total_pois_evaluated} POI đánh giá`}
                      actions={
                        <Badge tone={preview.can_publish ? 'green' : 'red'} dot>
                          {preview.can_publish ? 'Đủ điều kiện Publish' : 'Bị chặn do lỗi hình học'}
                        </Badge>
                      }
                    />
                    <div className="space-y-4 p-5">
                      <div className="grid gap-3 sm:grid-cols-4">
                        <MiniStat label="POI thay đổi địa bàn" value={preview.affected_poi_count} />
                        <MiniStat label="Assigned dự kiến" value={preview.projected_counts.assigned} />
                        <MiniStat label="Mơ hồ (Ambiguous)" value={preview.projected_counts.ambiguous} />
                        <MiniStat label="Ngoài phạm vi" value={preview.projected_counts.outside} />
                      </div>
                      {preview.sample_changes.length > 0 && (
                        <div className="overflow-x-auto rounded-lg border border-slate-200">
                          <table className="min-w-full text-left text-xs">
                            <thead className="bg-slate-50 text-slate-500">
                              <tr>
                                <th className="px-3 py-2">POI</th>
                                <th className="px-3 py-2">Đơn vị cũ</th>
                                <th className="px-3 py-2">Đơn vị mới ({preview.target_version})</th>
                                <th className="px-3 py-2">Trạng thái</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {preview.sample_changes.slice(0, 12).map((ch) => (
                                <tr key={ch.poi_id}>
                                  <td className="px-3 py-2 font-medium text-slate-900">{ch.poi_name}</td>
                                  <td className="px-3 py-2 text-slate-600">{ch.old_unit_code || '—'} · {ch.old_unit_name || 'Chưa gán'}</td>
                                  <td className="px-3 py-2 text-slate-800">{ch.new_unit_code || '—'} · {ch.new_unit_name || 'Ngoài/Mơ hồ'}</td>
                                  <td className="px-3 py-2"><Badge tone={statusBadgeTone(ch.new_status)}>{ch.new_status}</Badge></td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  </Card>
                )}

                {issues.length > 0 && (
                  <Card>
                    <CardHeader title="Hàng đợi lỗi hình học địa giới" description="Không tự sửa âm thầm; quản trị viên cần xử lý hoặc bỏ qua trước khi publish." />
                    <div className="divide-y divide-slate-100">
                      {issues.map((iss) => (
                        <div key={iss.id} className="flex flex-wrap items-center justify-between gap-3 p-4 text-sm">
                          <div>
                            <div className="flex items-center gap-2">
                              <AlertTriangle className="h-4 w-4 text-rose-500" />
                              <Badge tone={iss.severity === 'error' ? 'red' : 'amber'}>{iss.issue_type}</Badge>
                              <span className="font-medium text-slate-900">{iss.description}</span>
                            </div>
                          </div>
                          <div className="flex gap-2">
                            <Button size="sm" variant="secondary" loading={busy === iss.id} onClick={() => void handleResolveIssue(iss.id, 'resolved')}>
                              Đã sửa nguồn
                            </Button>
                            <Button size="sm" variant="ghost" loading={busy === iss.id} onClick={() => void handleResolveIssue(iss.id, 'ignored')}>
                              Bỏ qua
                            </Button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </Card>
                )}
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <Card className="p-4">
                <div className="flex flex-wrap items-center gap-4">
                  <Toggle checked={showPolygons} onChange={setShowPolygons} label="Polygon địa giới" />
                  <Toggle checked={showHexes} onChange={setShowHexes} label="Lưới H3" />
                  <Toggle checked={showPois} onChange={setShowPois} label={`POI (${pois.length})`} />
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-medium text-slate-500">H3 Res:</span>
                    <Select value={resMode} onChange={(e) => setResMode(e.target.value as 'auto' | '7' | '8' | '9' | '10')} className="w-auto py-1 text-xs">
                      <option value="auto">Tự động theo Zoom (R{zoomToH3Res(mapZoom)} · z={mapZoom.toFixed(1)})</option>
                      <option value="7">Cố định R7 (Overview)</option>
                      <option value="8">Cố định R8 (Roll-up)</option>
                      <option value="9">Cố định R9 (Chuẩn vận hành)</option>
                      <option value="10">Cố định R10 (Chi tiết)</option>
                    </Select>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-medium text-slate-500">Loại ô:</span>
                    <Select value={hexFilter} onChange={(e) => setHexFilter(e.target.value as 'all' | 'core' | 'border')} className="w-auto py-1 text-xs">
                      <option value="all">Core & Border</option>
                      <option value="core">Chỉ Core (nằm gọn 1 phường)</option>
                      <option value="border">Chỉ Border (giao ranh giới)</option>
                    </Select>
                  </div>
                  <div className="ml-auto flex items-center gap-2 text-xs">
                    <Badge tone="green" dot>Core H3 (R{overlayRes})</Badge>
                    <Badge tone="amber" dot>Border H3 (R{overlayRes})</Badge>
                  </div>
                </div>
              </Card>

              <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
                <Card className="overflow-hidden">
                  <div className="h-[540px] w-full">
                    <MapContainer center={[10.778, 106.699]} zoom={14.5} scrollWheelZoom style={{ height: '100%', width: '100%' }}>
                      <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                      <ZoomListener onZoomChange={setMapZoom} />
                      {showPolygons && targetPolygons.filter((p) => p.is_valid_geom).map((poly) => (
                        <LeafletGeoJSON
                          key={`ov-poly-${poly.id}-${version}`}
                          data={poly.geometry as unknown as GeoJsonObject}
                          style={{ color: '#1d4ed8', weight: 2, fillOpacity: 0.05 }}
                        />
                      ))}
                      {showHexes && overlayFeatures.map((feat) => {
                        const isBorder = feat.properties.intersection_type === 'border'
                        const isSelected = selectedCell?.cell === feat.properties.h3_cell
                        return (
                          <LeafletGeoJSON
                            key={`hex-${feat.properties.h3_cell}-r${feat.properties.res}-${isSelected}`}
                            data={feat as unknown as GeoJsonObject}
                            style={{
                              color: isSelected ? '#7c3aed' : isBorder ? '#d97706' : '#059669',
                              weight: isSelected ? 3 : isBorder ? 2 : 1.2,
                              dashArray: isBorder ? '4 3' : undefined,
                              fillColor: isBorder ? '#f59e0b' : '#10b981',
                              fillOpacity: isSelected ? 0.35 : isBorder ? 0.22 : 0.12,
                            }}
                            eventHandlers={{
                              click: () => { void handleInspectCell(feat.properties.h3_cell) },
                            }}
                          />
                        )
                      })}
                      {showPois && pois.map((poi) => (
                        <CircleMarker
                          key={`poi-${poi.poi_id}`}
                          center={[poi.latitude, poi.longitude]}
                          radius={6}
                          pathOptions={{
                            color: poi.assignment_status === 'ambiguous' ? '#d97706' : poi.assignment_status === 'outside' ? '#64748b' : '#047857',
                            fillColor: poi.assignment_status === 'ambiguous' ? '#fbbf24' : '#34d399',
                            fillOpacity: 0.9,
                            weight: 2,
                          }}
                        >
                          <Popup>
                            <strong>{poi.poi_name}</strong><br />
                            Địa bàn thật (tọa độ): <strong>{poi.admin_unit_name || 'Ngoài/Mơ hồ'}</strong> ({poi.assignment_status})<br />
                            H3 R9: <code>{poi.h3_r9}</code>
                          </Popup>
                        </CircleMarker>
                      ))}
                    </MapContainer>
                  </div>
                </Card>

                <Card>
                  <CardHeader
                    title={selectedCell ? `Ô H3: ${selectedCell.cell}` : 'Thanh tra ô H3 Core / Border'}
                    description={selectedCell ? `Res ${selectedCell.res} · Phân loại: ${selectedCell.intersection_type}` : 'Bấm vào một lục giác trên bản đồ để xem các địa bàn giao cắt và POI thực tế.'}
                    actions={selectedCell && <Badge tone={selectedCell.intersection_type === 'border' ? 'amber' : 'green'}>{selectedCell.intersection_type}</Badge>}
                  />
                  <div className="space-y-5 p-5">
                    {!selectedCell ? (
                      <EmptyState icon={Hexagon} title="Chưa chọn ô H3" description="Click vào ô viền cam (border) để kiểm tra nhiều phường cùng giao ô và đối chiếu địa bàn thật của POI." />
                    ) : (
                      <>
                        <div>
                          <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                            <Layers className="h-3.5 w-3.5" /> Địa bàn giao cắt ({selectedCell.units.length})
                          </h4>
                          {selectedCell.units.length === 0 ? (
                            <p className="text-xs text-slate-500">Ngoài phạm vi polygon đã nạp.</p>
                          ) : (
                            <div className="space-y-2">
                              {selectedCell.units.map((u) => (
                                <div key={u.unit_id} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs">
                                  <div>
                                    <p className="font-semibold text-slate-900">{u.unit_name}</p>
                                    <p className="text-slate-500">Mã: <code>{u.unit_code}</code></p>
                                  </div>
                                  <div className="text-right">
                                    <Badge tone={u.intersection_type === 'border' ? 'amber' : 'green'}>{u.intersection_type}</Badge>
                                    <p className="mt-1 text-slate-600">{(u.overlap_ratio * 100).toFixed(1)}%</p>
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>

                        <div>
                          <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                            <Eye className="h-3.5 w-3.5" /> POI trong ô ({selectedCell.pois.length})
                          </h4>
                          {selectedCell.pois.length === 0 ? (
                            <p className="text-xs text-slate-500">Chưa có POI trong ô này.</p>
                          ) : (
                            <div className="max-h-56 space-y-2 overflow-y-auto">
                              {selectedCell.pois.map((p) => (
                                <div key={p.id} className="rounded-lg bg-slate-50 p-2.5 text-xs">
                                  <p className="font-semibold text-slate-900">{p.name}</p>
                                  <p className="mt-0.5 text-slate-600">
                                    Đơn vị theo tọa độ: <strong>{p.true_admin_unit_name || 'Chưa gán'}</strong> ({p.true_admin_unit_code || '—'})
                                  </p>
                                  <p className="mt-0.5 text-[11px] text-slate-500">Trạng thái: {p.assignment_status} · {p.latitude.toFixed(5)}, {p.longitude.toFixed(5)}</p>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>

                        <Button
                          className="w-full"
                          icon={ClipboardList}
                          onClick={() => navigate(`/admin/map-tasks?version=${encodeURIComponent(version)}&cell=${encodeURIComponent(selectedCell.cell)}`)}
                        >
                          Giao gói việc cho ô H3 này
                        </Button>
                      </>
                    )}
                  </div>
                </Card>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}

function UnitBranch({ node, depth }: { node: AdminUnitTreeNode; depth: number }) {
  return (
    <div style={{ marginLeft: depth * 14 }} className="space-y-1">
      <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2 text-xs">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <code className="rounded bg-white px-1.5 py-0.5 font-mono text-[11px] text-slate-700 ring-1 ring-slate-200">{node.code}</code>
            <span className="truncate font-semibold text-slate-900">{node.name}</span>
          </div>
          <p className="mt-0.5 text-[11px] text-slate-500">
            {node.level} {node.is_historical ? '· Lịch sử' : '· Hiện hành'}
          </p>
        </div>
        <div className="shrink-0 text-right">
          <Badge tone={node.subtree_poi_count > 0 ? 'green' : 'gray'}>{node.subtree_poi_count} POI</Badge>
        </div>
      </div>
      {node.children.map((ch) => <UnitBranch key={ch.id} node={ch} depth={depth + 1} />)}
    </div>
  )
}

function MiniStat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-1 flex items-center gap-1.5 text-lg font-semibold text-slate-900">
        <CheckCircle2 className="h-4 w-4 text-brand-600" />
        {value}
      </p>
    </div>
  )
}
