import { useCallback, useEffect, useState } from 'react'
import { CircleMarker, MapContainer, Polygon, Polyline, Popup, TileLayer } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import {
  Box,
  CheckCircle2,
  DoorOpen,
  Download,
  Eye,
  Layers,
  RotateCcw,
  Save,
  ShieldCheck,
} from 'lucide-react'
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  Field,
  Input,
  PageHeader,
  Spinner,
  StatCard,
  StatusBadge,
  Tabs,
  useToast,
} from '../../components/ui'
import { errorMessage } from '../../lib/api'
import {
  adminDigitalTwinApi,
  type BeforeAfterOverlayResponse,
  type EntranceQcRow,
  type FootprintQcRow,
  type LandmarkAssetItem,
  type TransformVersionRecord,
} from '../../lib/adminDigitalTwin'

type TwinAdminTab = 'assets' | 'footprints' | 'entrances' | 'preview'

const IOU_TIER_BADGE: Record<FootprintQcRow['tier'], [string, 'green' | 'brand' | 'amber' | 'red' | 'gray']> = {
  excellent: ['Rất khớp (≥ 0.85)', 'green'],
  good: ['Khớp tốt (0.70–0.85)', 'brand'],
  fair: ['Trung bình (0.50–0.70)', 'amber'],
  poor: ['Lệch cao (< 0.50)', 'red'],
  unknown: ['Chưa có mẫu độc lập (Unknown)', 'gray'],
}

export function AdminDigitalTwinPage() {
  const toast = useToast()
  const [tab, setTab] = useState<TwinAdminTab>('assets')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)

  const [assets, setAssets] = useState<LandmarkAssetItem[]>([])
  const [selectedAsset, setSelectedAsset] = useState<LandmarkAssetItem | null>(null)
  const [versions, setVersions] = useState<TransformVersionRecord[]>([])

  // Transform form
  const [latInput, setLatInput] = useState('')
  const [lonInput, setLonInput] = useState('')
  const [altInput, setAltInput] = useState('0')
  const [headingInput, setHeadingInput] = useState('0')
  const [scaleInput, setScaleInput] = useState('28')
  const [reasonInput, setReasonInput] = useState('Căn chỉnh điểm neo và hướng mặt tiền mô hình 3D')
  const [rollbackReason, setRollbackReason] = useState('')

  // QC reports
  const [footprintRows, setFootprintRows] = useState<FootprintQcRow[]>([])
  const [meanIou, setMeanIou] = useState<number | null>(null)
  const [entranceRows, setEntranceRows] = useState<EntranceQcRow[]>([])

  // Before / After visual preview
  const [previewPoiId, setPreviewPoiId] = useState('')
  const [propLat, setPropLat] = useState('')
  const [propLon, setPropLon] = useState('')
  const [overlayData, setOverlayData] = useState<BeforeAfterOverlayResponse | null>(null)

  const selectAssetForEdit = useCallback(async (asset: LandmarkAssetItem) => {
    setSelectedAsset(asset)
    setLatInput(String(asset.anchor_lat))
    setLonInput(String(asset.anchor_lon))
    setAltInput(String(asset.altitude_m))
    setHeadingInput(String(asset.heading_deg))
    setScaleInput(String(asset.scale_m))
    if (asset.poi_id) {
      setPreviewPoiId(asset.poi_id)
      setPropLat(String((asset.anchor_lat + 0.00025).toFixed(6)))
      setPropLon(String((asset.anchor_lon + 0.00025).toFixed(6)))
    }
    try {
      const verRes = await adminDigitalTwinApi.listTransformVersions(asset.glb_id)
      setVersions(verRes.versions)
    } catch {
      setVersions([])
    }
  }, [])

  const loadAll = useCallback(async () => {
    setLoading(true)
    try {
      const [assetList, fpRes, entRes] = await Promise.all([
        adminDigitalTwinApi.listAssets(),
        adminDigitalTwinApi.footprintsQc(),
        adminDigitalTwinApi.entrancesQc(),
      ])
      setAssets(assetList)
      setFootprintRows(fpRes.items)
      setMeanIou(fpRes.mean_iou)
      setEntranceRows(entRes.items)
      if (assetList[0]) {
        await selectAssetForEdit(assetList[0])
      }
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setLoading(false)
    }
  }, [selectAssetForEdit, toast])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  const handleSaveTransform = async () => {
    if (!selectedAsset) return
    setBusy('save-transform')
    try {
      await adminDigitalTwinApi.updateTransform(selectedAsset.glb_id, {
        anchor_lat: Number(latInput),
        anchor_lon: Number(lonInput),
        altitude_m: Number(altInput),
        heading_deg: Number(headingInput),
        scale_m: Number(scaleInput),
        reason: reasonInput.trim() || 'Hiệu chỉnh mô hình 3D',
      })
      toast.success('Đã lưu phiên bản thông số 3D mới (tọa độ POI gốc được giữ nguyên).')
      const assetList = await adminDigitalTwinApi.listAssets()
      setAssets(assetList)
      const updated = assetList.find((a) => a.glb_id === selectedAsset.glb_id)
      if (updated) await selectAssetForEdit(updated)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusy(null)
    }
  }

  const handleRollbackTransform = async (verNum: number) => {
    if (!selectedAsset) return
    if (rollbackReason.trim().length < 3) {
      toast.error('Nhập lý do khôi phục tối thiểu 3 ký tự.')
      return
    }
    setBusy(`rb-${verNum}`)
    try {
      await adminDigitalTwinApi.rollbackTransform(selectedAsset.glb_id, {
        target_version_number: verNum,
        reason: rollbackReason.trim(),
      })
      toast.success(`Đã khôi phục thông số hiệu chỉnh về bản chụp v${verNum}.`)
      setRollbackReason('')
      const assetList = await adminDigitalTwinApi.listAssets()
      setAssets(assetList)
      const updated = assetList.find((a) => a.glb_id === selectedAsset.glb_id)
      if (updated) await selectAssetForEdit(updated)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusy(null)
    }
  }

  const handleDownloadFootprintCsv = async () => {
    setBusy('fp-csv')
    try {
      const csvText = await adminDigitalTwinApi.downloadFootprintsCsv()
      const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'footprint_iou_qc.csv'
      a.click()
      URL.revokeObjectURL(url)
      toast.success('Đã tải báo cáo CSV kiểm định IoU khối nhà.')
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusy(null)
    }
  }

  const handleLoadBeforeAfter = async () => {
    if (!previewPoiId.trim()) {
      toast.error('Chọn hoặc nhập mã POI để xem đối chiếu Trước / Sau.')
      return
    }
    setBusy('preview')
    try {
      const res = await adminDigitalTwinApi.beforeAfterOverlay(previewPoiId.trim(), {
        proposed_lat: propLat ? Number(propLat) : undefined,
        proposed_lon: propLon ? Number(propLon) : undefined,
        mode: 'walking',
      })
      setOverlayData(res)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Đang tải kho mô hình 3D & bộ kiểm định hình học…" />

  const validCount = assets.filter((a) => a.glb_valid && a.review_status === 'approved').length
  const totalSizeMb = assets.reduce((acc, a) => acc + (a.file_size_bytes ?? 0), 0) / (1024 * 1024)

  return (
    <>
      <PageHeader
        title="Bản sao Số 3D & Kiểm định Hình học"
        description="Quản lý danh mục mô hình GLB, hiệu chỉnh tọa độ neo & tỷ lệ theo phiên bản, kiểm định độ khớp khối nhà (IoU), sai số cổng tiếp cận và đối chiếu Trước / Sau."
        actions={
          <Button
            variant="secondary"
            icon={Download}
            loading={busy === 'fp-csv'}
            onClick={handleDownloadFootprintCsv}
          >
            Xuất CSV Kiểm định Khối nhà
          </Button>
        }
      />

      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Mô hình GLB đạt chuẩn"
          value={`${validCount} / ${assets.length}`}
          icon={Box}
          tone="brand"
          hint={`Tổng dung lượng kho: ${totalSizeMb.toFixed(1)} MB (tải lười theo vùng nhìn)`}
        />
        <StatCard
          label="Độ khớp Khối nhà TB (IoU)"
          value={meanIou !== null ? `${(meanIou * 100).toFixed(1)}%` : '—'}
          icon={Layers}
          tone="green"
          hint={`${footprintRows.filter((r) => r.iou !== null).length} khối có đa giác đối chứng độc lập`}
        />
        <StatCard
          label="Cổng tiếp cận đã kiểm nối đường"
          value={entranceRows.filter((r) => r.qc_status === 'pass').length}
          icon={DoorOpen}
          tone="violet"
          hint={`Tổng ${entranceRows.length} cổng tiếp cận đang hoạt động`}
        />
        <StatCard
          label="Cơ chế dự phòng hình học"
          value="Khối đùn 3D"
          icon={ShieldCheck}
          tone="amber"
          hint="Tự động chuyển sang khối nhà 3D khi model lỗi hoặc ngoài mức zoom"
        />
      </div>

      <div className="mb-5">
        <Tabs
          value={tab}
          onChange={setTab}
          items={[
            { value: 'assets', label: 'Kho Tài sản GLB & Hiệu chỉnh', count: assets.length },
            { value: 'footprints', label: 'Kiểm định Khối nhà (IoU)', count: footprintRows.length },
            { value: 'entrances', label: 'Kiểm định Cổng vào & Nối đường', count: entranceRows.length },
            { value: 'preview', label: 'Đối chiếu Trước / Sau trên Bản đồ' },
          ]}
        />
      </div>

      {/* ---------------- TAB 1: ASSET REGISTRY & TRANSFORM EDITOR ---------------- */}
      {tab === 'assets' && (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <Card className="overflow-hidden">
              <CardHeader
                title="Danh sách Tài sản 3D (Asset Registry)"
                description="Liên kết tường minh qua mã POI và mã khối nhà, không ghép theo tên."
              />
              <div className="divide-y divide-slate-100">
                {assets.map((asset) => {
                  const mb = asset.file_size_bytes ? (asset.file_size_bytes / (1024 * 1024)).toFixed(1) : '—'
                  return (
                    <button
                      key={asset.glb_id}
                      type="button"
                      onClick={() => void selectAssetForEdit(asset)}
                      className={`flex w-full items-start justify-between gap-3 px-4 py-3.5 text-left text-sm transition hover:bg-slate-50 ${
                        selectedAsset?.glb_id === asset.glb_id ? 'bg-brand-50/70' : ''
                      }`}
                    >
                      <div className="min-w-0">
                        <p className="font-semibold text-slate-900">{asset.display_name}</p>
                        <p className="truncate font-mono text-xs text-slate-500">
                          {asset.glb_id} · v{asset.version} · {mb} MB
                        </p>
                        <p className="mt-0.5 truncate text-xs text-slate-500">
                          POI: {asset.poi_id || 'Ngoài vùng lập lịch'}
                        </p>
                      </div>
                      <div className="flex flex-col items-end gap-1">
                        <StatusBadge status={asset.review_status} />
                        <Badge tone={asset.glb_valid ? 'green' : 'red'}>
                          {asset.glb_valid ? 'glTF 2.0 hợp lệ' : 'Fallback khối đùn'}
                        </Badge>
                      </div>
                    </button>
                  )
                })}
              </div>
            </Card>
          </div>

          <div className="space-y-6 lg:col-span-7">
            {selectedAsset && (
              <>
                <Card>
                  <CardHeader
                    title={`Hiệu chỉnh Transform 3D: ${selectedAsset.display_name}`}
                    description={`URI có phiên bản: ${selectedAsset.versioned_uri} · Bản quyền: ${selectedAsset.license}`}
                  />
                  <div className="grid gap-4 p-5 sm:grid-cols-2">
                    <Field label="Vĩ độ điểm neo (Anchor Latitude)" required>
                      <Input value={latInput} onChange={(e) => setLatInput(e.target.value)} />
                    </Field>
                    <Field label="Kinh độ điểm neo (Anchor Longitude)" required>
                      <Input value={lonInput} onChange={(e) => setLonInput(e.target.value)} />
                    </Field>
                    <Field label="Chiều cao quy chuẩn thực tế (Scale - mét)" required>
                      <Input value={scaleInput} onChange={(e) => setScaleInput(e.target.value)} />
                    </Field>
                    <Field label="Góc xoay mặt tiền (Heading 0..360°)" required>
                      <Input value={headingInput} onChange={(e) => setHeadingInput(e.target.value)} />
                    </Field>
                    <Field label="Cao độ nền (Altitude - mét)">
                      <Input value={altInput} onChange={(e) => setAltInput(e.target.value)} />
                    </Field>
                    <Field label="Mức zoom tối thiểu tải GLB">
                      <Input value={String(selectedAsset.lod_min_zoom)} disabled />
                    </Field>
                    <Field label="Lý do hiệu chỉnh" className="sm:col-span-2">
                      <Input value={reasonInput} onChange={(e) => setReasonInput(e.target.value)} />
                    </Field>
                  </div>
                  <div className="flex items-center justify-between border-t border-slate-100 bg-slate-50/70 px-5 py-3.5 text-xs text-slate-500">
                    <span>Lưu hiệu chỉnh chỉ cập nhật ma trận đặt mô hình 3D, không làm sai lệch tọa độ POI gốc.</span>
                    <Button
                      icon={Save}
                      loading={busy === 'save-transform'}
                      onClick={handleSaveTransform}
                    >
                      Lưu phiên bản Transform
                    </Button>
                  </div>
                </Card>

                <Card>
                  <CardHeader
                    title="Lịch sử phiên bản Transform & Khôi phục"
                    description="Khôi phục bất kỳ thông số neo/tỷ lệ cũ nào bằng cách tạo phiên bản mới."
                  />
                  <div className="space-y-3 p-5">
                    <Input
                      value={rollbackReason}
                      onChange={(e) => setRollbackReason(e.target.value)}
                      placeholder="Nhập lý do khôi phục thông số trước khi bấm hoàn tác…"
                    />
                    <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                      {versions.map((ver) => (
                        <div key={ver.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-sm">
                          <div>
                            <p className="font-semibold text-slate-900">
                              v{ver.version_number} · Cao {ver.scale_m} m · Góc {ver.heading_deg}°
                            </p>
                            <p className="text-xs text-slate-500">
                              ({ver.anchor_lat.toFixed(6)}, {ver.anchor_lon.toFixed(6)}) · {ver.reason}
                            </p>
                          </div>
                          {ver.version_number !== selectedAsset.version && (
                            <Button
                              size="sm"
                              variant="secondary"
                              icon={RotateCcw}
                              loading={busy === `rb-${ver.version_number}`}
                              onClick={() => void handleRollbackTransform(ver.version_number)}
                            >
                              Khôi phục v{ver.version_number}
                            </Button>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                </Card>
              </>
            )}
          </div>
        </div>
      )}

      {/* ---------------- TAB 2: FOOTPRINT IOU QUALITY CONTROL ---------------- */}
      {tab === 'footprints' && (
        <Card className="overflow-hidden">
          <CardHeader
            title="Kiểm định Hình học Khối công trình (IoU trong hệ quy chiếu mét phẳng)"
            description="Đối chiếu đa giác chân công trình với nguồn khảo sát độc lập; các công trình chưa có mẫu tham chiếu độc lập được ghi rõ trạng thái Unknown."
          />
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3 text-left font-medium">Công trình / Địa điểm</th>
                  <th className="px-4 py-3 text-left font-medium">Mã GLB</th>
                  <th className="px-4 py-3 text-right font-medium">Chiều cao</th>
                  <th className="px-4 py-3 text-right font-medium">Giao (m²)</th>
                  <th className="px-4 py-3 text-right font-medium">Hợp (m²)</th>
                  <th className="px-4 py-3 text-right font-medium">Chỉ số IoU</th>
                  <th className="px-4 py-3 text-left font-medium">Phân mức</th>
                  <th className="px-4 py-3 text-left font-medium">Nguồn tham chiếu</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {footprintRows.map((row) => {
                  const [tierLabel, tierTone] = IOU_TIER_BADGE[row.tier]
                  return (
                    <tr key={row.footprint_id}>
                      <td className="px-4 py-3 font-medium text-slate-900">{row.poi_name}</td>
                      <td className="px-4 py-3 font-mono text-xs text-slate-500">{row.glb_id || '—'}</td>
                      <td className="px-4 py-3 text-right">
                        {row.height_m !== null ? `${row.height_m} m` : 'Ước tính'}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs">
                        {row.intersection_m2 !== null ? row.intersection_m2.toFixed(1) : 'unknown'}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs">
                        {row.union_m2 !== null ? row.union_m2.toFixed(1) : 'unknown'}
                      </td>
                      <td className="px-4 py-3 text-right font-semibold">
                        {row.iou !== null ? row.iou.toFixed(4) : 'unknown'}
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone={tierTone}>{tierLabel}</Badge>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500">{row.reference_source}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* ---------------- TAB 3: ENTRANCE SNAP & CONNECTIVITY QC ---------------- */}
      {tab === 'entrances' && (
        <div className="space-y-4">
          <Alert tone="brand" title="Phân tách chỉ số kiểm định Cổng tiếp cận và Khối công trình">
            Độ chính xác của cổng vào được đo bằng khoảng cách trắc địa (mét) và khả năng nối vào mạng lưới đường đi thực tế, hoàn toàn tách biệt với chỉ số IoU của mặt bằng tòa nhà.
          </Alert>
          <Card className="overflow-hidden">
            <CardHeader title="Bảng Kiểm định Cổng tiếp cận & Kết nối Định tuyến" />
            {entranceRows.length === 0 ? (
              <EmptyState icon={DoorOpen} title="Chưa có cổng tiếp cận nào" />
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full text-sm">
                  <thead className="table-head">
                    <tr>
                      <th className="px-4 py-3 text-left font-medium">Địa điểm</th>
                      <th className="px-4 py-3 text-left font-medium">Tên cổng tiếp cận</th>
                      <th className="px-4 py-3 text-left font-medium">Loại lối vào</th>
                      <th className="px-4 py-3 text-right font-medium">Cách tâm POI (m)</th>
                      <th className="px-4 py-3 text-right font-medium">Độ lệch bắt đường (m)</th>
                      <th className="px-4 py-3 text-left font-medium">Trạng thái nối mạng đường</th>
                      <th className="px-4 py-3 text-left font-medium">Kết luận QC</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {entranceRows.map((row) => (
                      <tr key={row.entrance_id}>
                        <td className="px-4 py-3 font-medium text-slate-900">{row.poi_name}</td>
                        <td className="px-4 py-3">
                          {row.label} {row.is_primary && <Badge tone="green">Chính</Badge>}
                        </td>
                        <td className="px-4 py-3 text-slate-500">{row.access_type}</td>
                        <td className="px-4 py-3 text-right font-mono text-xs">{row.offset_from_poi_center_m}</td>
                        <td className="px-4 py-3 text-right font-mono text-xs">
                          {row.road_snap_offset_m !== null ? row.road_snap_offset_m : '—'}
                        </td>
                        <td className="px-4 py-3">{row.road_network_status}</td>
                        <td className="px-4 py-3">
                          <Badge tone={row.qc_status === 'pass' ? 'green' : 'amber'}>
                            {row.qc_status === 'pass' ? 'Đạt chuẩn' : row.qc_status}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {/* ---------------- TAB 4: ADMIN BEFORE / AFTER OVERLAY PREVIEW ---------------- */}
      {tab === 'preview' && (
        <div className="space-y-5">
          <Card className="p-5">
            <div className="grid gap-4 sm:grid-cols-4">
              <Field label="Mã POI kiểm tra">
                <Input
                  value={previewPoiId}
                  onChange={(e) => setPreviewPoiId(e.target.value)}
                  placeholder="Nhập mã POI…"
                />
              </Field>
              <Field label="Vĩ độ cổng đề xuất mới">
                <Input value={propLat} onChange={(e) => setPropLat(e.target.value)} />
              </Field>
              <Field label="Kinh độ cổng đề xuất mới">
                <Input value={propLon} onChange={(e) => setPropLon(e.target.value)} />
              </Field>
              <div className="flex items-end">
                <Button icon={Eye} loading={busy === 'preview'} onClick={handleLoadBeforeAfter}>
                  Dựng lớp phủ Trước / Sau
                </Button>
              </div>
            </div>
          </Card>

          {overlayData && (
            <Card className="overflow-hidden">
              <CardHeader
                title={`Đối chiếu Trước / Sau: ${overlayData.poi_name}`}
                description={`Độ lệch cổng: ${overlayData.after_target.shift_meters} m · Chênh lệch ETA: ${
                  overlayData.routes.eta_delta_sec !== null ? `${overlayData.routes.eta_delta_sec} giây` : '0 giây'
                } · Bản đồ chỉ hiển thị bản xem trước, thao tác phát hành thực hiện tại trình quản trị danh mục.`}
              />
              <div className="h-[460px] w-full">
                <MapContainer
                  center={[overlayData.after_target.latitude, overlayData.after_target.longitude]}
                  zoom={16}
                  className="h-full w-full z-0"
                >
                  <TileLayer
                    attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  />

                  {overlayData.affected_cells.map((cell) => (
                    <Polygon
                      key={cell.h3_cell}
                      positions={(cell.geojson.coordinates[0] || []).map(([lon, lat]) => [lat, lon] as [number, number])}
                      pathOptions={{
                        color: cell.role === 'old' ? '#64748b' : '#10b981',
                        weight: 2,
                        fillOpacity: 0.1,
                      }}
                    />
                  ))}

                  {overlayData.footprints.map((fp, idx) => (
                    <Polygon
                      key={`fp-${idx}`}
                      positions={(fp.coordinates[0] || []).map(([lon, lat]) => [lat, lon] as [number, number])}
                      pathOptions={{ color: '#0f766e', weight: 2, fillColor: '#14b8a6', fillOpacity: 0.25 }}
                    />
                  ))}

                  {overlayData.routes.before.geometry && (
                    <Polyline
                      positions={overlayData.routes.before.geometry.coordinates.map(
                        ([lon, lat]) => [lat, lon] as [number, number],
                      )}
                      pathOptions={{ color: '#64748b', weight: 4, dashArray: '6 6' }}
                    />
                  )}

                  {overlayData.routes.after.geometry && (
                    <Polyline
                      positions={overlayData.routes.after.geometry.coordinates.map(
                        ([lon, lat]) => [lat, lon] as [number, number],
                      )}
                      pathOptions={{ color: '#059669', weight: 5 }}
                    />
                  )}

                  <CircleMarker
                    center={[overlayData.before_target.latitude, overlayData.before_target.longitude]}
                    radius={8}
                    pathOptions={{ color: '#ffffff', weight: 2, fillColor: '#64748b', fillOpacity: 1 }}
                  >
                    <Popup>Cổng hiện hành (Trước)</Popup>
                  </CircleMarker>

                  <CircleMarker
                    center={[overlayData.after_target.latitude, overlayData.after_target.longitude]}
                    radius={9}
                    pathOptions={{ color: '#ffffff', weight: 2, fillColor: '#10b981', fillOpacity: 1 }}
                  >
                    <Popup>
                      <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Cổng đề xuất (Sau)
                      </span>
                    </Popup>
                  </CircleMarker>
                </MapContainer>
              </div>
            </Card>
          )}
        </div>
      )}
    </>
  )
}
