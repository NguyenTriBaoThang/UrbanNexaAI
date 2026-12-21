import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { GeoJSON as LeafletGeoJSON, MapContainer, Popup, TileLayer } from 'react-leaflet'
import type { GeoJsonObject } from 'geojson'
import 'leaflet/dist/leaflet.css'
import { Award, BarChart3, CheckCircle2, Download, Hexagon, Plus, ShieldCheck } from 'lucide-react'
import {
  Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Input, Modal, PageHeader, Select, Spinner, StatCard, Tabs, useToast,
} from '../../components/ui'
import { errorMessage } from '../../lib/api'
import { formatDateTime } from '../../lib/format'
import {
  adminMapOpsApi,
  type BoundaryManifestItem,
  type KPILeaderboardItem,
  type KPIPeriodItem,
  type MapOpsDashboardResponse,
} from '../../lib/adminMapOps'

type TabKey = 'coverage' | 'quality' | 'kpi'

function heatColor(level: string): string {
  if (level === 'covered_high') return '#059669'
  if (level === 'covered_low') return '#d97706'
  if (level === 'excluded') return '#e11d48'
  return '#64748b'
}

export function AdminQualityDashboardPage() {
  const toast = useToast()
  const [tab, setTab] = useState<TabKey>('coverage')
  const [manifests, setManifests] = useState<BoundaryManifestItem[]>([])
  const [version, setVersion] = useState('')
  const [unitId, setUnitId] = useState('')
  const [periods, setPeriods] = useState<KPIPeriodItem[]>([])
  const [periodId, setPeriodId] = useState('')
  const [data, setData] = useState<MapOpsDashboardResponse | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')

  // Exclusion modal (M1-54)
  const [exclOpen, setExclOpen] = useState(false)
  const [exclCell, setExclCell] = useState('')
  const [exclEligible, setExclEligible] = useState(false)
  const [exclReason, setExclReason] = useState('water_body')
  const [exclNote, setExclNote] = useState('')

  // KPI period modal (M1-55)
  const [kpiOpen, setKpiOpen] = useState(false)
  const [periodKey, setPeriodKey] = useState('2026-Q4')
  const [startsAt, setStartsAt] = useState('2026-01-01T00:00:00Z')
  const [endsAt, setEndsAt] = useState('2027-01-01T00:00:00Z')
  const [cellWeight, setCellWeight] = useState('2.0')
  const [closePeriod, setClosePeriod] = useState(false)

  // KPI manual adjust modal
  const [adjTarget, setAdjTarget] = useState<KPILeaderboardItem | null>(null)
  const [adjDelta, setAdjDelta] = useState('0')
  const [adjReason, setAdjReason] = useState('')

  const loadBase = useCallback(async () => {
    try {
      const m = await adminMapOpsApi.manifests()
      setManifests(m)
      if (!version && m.length) {
        const pub = m.find((x) => x.status === 'published') ?? m[0]
        setVersion(pub.version)
      }
    } catch (err) {
      setError(errorMessage(err))
    }
  }, [version])

  const loadDashboard = useCallback(async () => {
    if (!version) return
    setError('')
    try {
      const [dash, kp] = await Promise.all([
        adminMapOpsApi.dashboard(version, unitId || undefined, periodId || undefined),
        adminMapOpsApi.kpiPeriods(version),
      ])
      setData(dash)
      setPeriods(kp)
    } catch (err) {
      setError(errorMessage(err))
    }
  }, [version, unitId, periodId])

  useEffect(() => {
    void loadBase()
  }, [loadBase])

  useEffect(() => {
    void loadDashboard()
  }, [loadDashboard])

  async function handleExportCsv() {
    if (!version) return
    setBusy('csv')
    try {
      const csv = await adminMapOpsApi.exportReportCsv(version, periodId || undefined)
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `mapops-report-${version}.csv`
      a.click()
      URL.revokeObjectURL(url)
      toast.success(`Đã xuất báo cáo CSV cho phiên bản ${version}.`)
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleSaveExclusion(event: FormEvent) {
    event.preventDefault()
    if (!version) return
    setBusy('excl')
    try {
      await adminMapOpsApi.setCellEligibility({
        boundary_version: version,
        cell: exclCell.trim(),
        is_eligible: exclEligible,
        exclusion_reason: exclReason.trim(),
        note: exclNote.trim(),
      })
      toast.success('Đã cập nhật quy tắc mẫu số ô H3.')
      setExclOpen(false)
      await loadDashboard()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleCreateKpi(event: FormEvent) {
    event.preventDefault()
    if (!version) return
    setBusy('kpi')
    try {
      const res = await adminMapOpsApi.computeKpiPeriod({
        period_key: periodKey.trim(),
        boundary_version: version,
        starts_at: startsAt.trim(),
        ends_at: endsAt.trim(),
        new_cell_weight: Number(cellWeight) || 2.0,
        close_period: closePeriod,
      })
      setPeriodId(res.id)
      toast.success(closePeriod ? 'Đã chốt kỳ KPI & khóa quyền thưởng chống trùng.' : 'Đã tính thử kỳ KPI (draft).')
      setKpiOpen(false)
      await loadDashboard()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleAdjustKpi(event: FormEvent) {
    event.preventDefault()
    if (!adjTarget || !data?.kpi) return
    setBusy('adj')
    try {
      await adminMapOpsApi.adjustKpiEntry(data.kpi.id, adjTarget.id, Number(adjDelta), adjReason)
      toast.success('Đã lưu điều chỉnh KPI kèm audit log.')
      setAdjTarget(null)
      setAdjReason('')
      await loadDashboard()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  if (!version && manifests.length === 0 && !error) {
    return (
      <div className="space-y-6">
        <PageHeader title="Chất lượng POI, Độ phủ H3 & KPI MapOps" description="Đo lường độ phủ không gian R9, điểm chất lượng hồ sơ và bảng xếp hạng chống thưởng lặp." />
        <Card><EmptyState icon={BarChart3} title="Chưa có dữ liệu địa giới" description="Hãy vào mục Địa giới & Overlay H3 để nạp bộ Pilot 4 phường trước khi xem dashboard." /></Card>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Chất lượng POI, Độ phủ H3 & KPI MapOps"
        description="Số liệu khớp danh mục công bố theo đúng boundary_version, khử trùng lặp ô biên khi roll-up và minh bạch mẫu số."
        actions={
          <div className="flex flex-wrap gap-2">
            <Select value={version} onChange={(e) => { setVersion(e.target.value); setUnitId(''); setPeriodId('') }} className="w-auto">
              {manifests.map((m) => <option key={m.version} value={m.version}>{m.version} ({m.status})</option>)}
            </Select>
            <Button variant="secondary" icon={Hexagon} onClick={() => setExclOpen(true)}>Loại trừ ô mẫu số</Button>
            <Button variant="secondary" icon={Plus} onClick={() => setKpiOpen(true)}>Tính / Chốt kỳ KPI</Button>
            <Button icon={Download} loading={busy === 'csv'} disabled={!version} onClick={() => void handleExportCsv()}>Xuất CSV</Button>
          </div>
        }
      />

      {error && <Alert tone="red">{error}</Alert>}

      {!data ? (
        <Spinner />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Độ phủ không gian H3 R9"
              value={`${data.coverage.totals.coverage_pct}%`}
              icon={Hexagon}
              tone="brand"
              hint={`${data.coverage.totals.covered_r9_cells}/${data.coverage.totals.eligible_r9_cells} ô đủ ĐK · loại ${data.coverage.totals.excluded_r9_cells} ô · khử trùng ${data.coverage.totals.shared_border_cells_deduped} ô biên`}
            />
            <StatCard
              label="Điểm chất lượng trung bình"
              value={`${data.quality_summary.average_score}/100`}
              icon={ShieldCheck}
              tone="green"
              hint={`${data.quality_summary.verified_eligible_count} POI đủ chuẩn xác minh · ${data.quality_summary.incomplete_count} POI thiếu trường/nguồn`}
            />
            <StatCard
              label="Danh mục công bố (khớp DB)"
              value={data.catalog_summary.verified_published_pois}
              icon={CheckCircle2}
              tone="green"
              hint={`Tổng hoạt động: ${data.catalog_summary.total_active_pois} · chờ duyệt: ${data.catalog_summary.pending_pois} · trùng mở: ${data.catalog_summary.open_duplicate_candidates}`}
            />
            <StatCard
              label="Thiếu chứng cứ / Mơ hồ biên"
              value={`${data.missing_data_summary.missing_verified_evidence_pois} / ${data.missing_data_summary.ambiguous_admin_pois}`}
              icon={Award}
              tone="amber"
              hint={`Thời điểm đo: ${formatDateTime(data.as_of)}`}
            />
          </div>

          <Alert tone="brand" title={`Định nghĩa mẫu số (${data.boundary_version}) · Công thức ${data.quality_formula_version}`}>
            {data.coverage.denominator_definition} Tổng naive theo từng phường là {data.coverage.totals.naive_ward_eligible_sum} ô; sau khử trùng ô giao ranh còn <strong>{data.coverage.totals.eligible_r9_cells} ô duy nhất</strong>.
          </Alert>

          <Tabs
            value={tab}
            onChange={setTab}
            items={[
              { value: 'coverage', label: 'Heatmap & Độ phủ theo địa bàn (M1-54/56)' },
              { value: 'quality', label: 'Thành phần chất lượng POI (M1-53)', count: data.quality_summary.items.length },
              { value: 'kpi', label: 'KPI & Bảng xếp hạng (M1-55)', count: data.kpi?.entries.length },
            ]}
          />

          {tab === 'coverage' && (
            <div className="space-y-6">
              <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_420px]">
                <Card className="overflow-hidden">
                  <CardHeader
                    title="Heatmap Độ phủ & Chất lượng theo ô H3 R9"
                    description="Xanh: phủ đạt chuẩn (>=70đ) · Cam: phủ yếu/chờ duyệt · Xám: chưa có POI · Đỏ: loại trừ khỏi mẫu số."
                    actions={
                      <Select value={unitId} onChange={(e) => setUnitId(e.target.value)} className="w-auto py-1 text-xs">
                        <option value="">Toàn thành phố (khử trùng ô biên)</option>
                        {data.coverage.units.map((u) => (
                          <option key={u.unit_id} value={u.unit_id}>{u.unit_code} · {u.unit_name}</option>
                        ))}
                      </Select>
                    }
                  />
                  <div className="h-[440px] w-full">
                    <MapContainer center={[10.778, 106.699]} zoom={14} scrollWheelZoom style={{ height: '100%', width: '100%' }}>
                      <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                      {data.heatmap_cells.map((hc) => (
                        <LeafletGeoJSON
                          key={`hm-${hc.cell}-${hc.heat_level}`}
                          data={hc.geometry as unknown as GeoJsonObject}
                          style={{
                            color: heatColor(hc.heat_level),
                            weight: hc.intersection_type === 'border' ? 2 : 1,
                            fillColor: heatColor(hc.heat_level),
                            fillOpacity: hc.heat_level === 'uncovered' ? 0.12 : 0.35,
                          }}
                        >
                          <Popup>
                            <strong>H3 {hc.cell}</strong> ({hc.intersection_type})<br />
                            Trạng thái: {hc.heat_level}{hc.exclusion_reason ? ` (${hc.exclusion_reason})` : ''}<br />
                            POI hợp lệ: {hc.verified_pois}/{hc.total_pois} · Điểm TB: {hc.avg_quality_score}
                          </Popup>
                        </LeafletGeoJSON>
                      ))}
                    </MapContainer>
                  </div>
                </Card>

                <Card className="overflow-hidden">
                  <CardHeader title="Drill-down theo Đơn vị hành chính" description="Roll-up cấp cha dùng hợp tập ô H3 duy nhất." />
                  <div className="max-h-[440px] overflow-y-auto">
                    <table className="min-w-full text-left text-xs">
                      <thead className="bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-3 py-2">Địa bàn</th>
                          <th className="px-3 py-2">Phủ / Mẫu số</th>
                          <th className="px-3 py-2">Loại trừ</th>
                          <th className="px-3 py-2">Tỷ lệ</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {data.coverage.units.map((u) => (
                          <tr key={u.unit_id} className="hover:bg-slate-50">
                            <td className="px-3 py-2">
                              <p className="font-semibold text-slate-900">{u.unit_name}</p>
                              <p className="text-[11px] text-slate-500">{u.unit_code} · {u.level}</p>
                            </td>
                            <td className="px-3 py-2 font-mono">{u.covered_r9_cells}/{u.eligible_r9_cells}</td>
                            <td className="px-3 py-2 text-rose-600">{u.excluded_r9_cells}</td>
                            <td className="px-3 py-2 font-semibold text-brand-700">{u.coverage_pct}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              </div>
            </div>
          )}

          {tab === 'quality' && (
            <Card className="overflow-hidden">
              <CardHeader
                title="Chi tiết điểm chất lượng POI (có version poi-q-v1)"
                description="Hồ sơ thiếu trường bắt buộc hoặc thiếu bằng chứng còn hạn sẽ không được tính là verified dù cờ verification_status là verified."
              />
              <div className="overflow-x-auto">
                <table className="min-w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Địa điểm</th>
                      <th className="px-4 py-3">Trạng thái</th>
                      <th className="px-4 py-3">Tổng điểm</th>
                      <th className="px-4 py-3">Đủ ĐK Verified</th>
                      <th className="px-4 py-3">Thành phần (Đủ/Nguồn/Tọa độ/Evidence/Mới/Status)</th>
                      <th className="px-4 py-3">Thiếu sót</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.quality_summary.items.map((q) => (
                      <tr key={q.poi_id}>
                        <td className="px-4 py-3 font-medium text-slate-900">{q.poi_name}</td>
                        <td className="px-4 py-3"><Badge tone={q.counted_as_verified ? 'green' : 'amber'}>{q.verification_status}</Badge></td>
                        <td className="px-4 py-3 font-semibold">{q.total_score}</td>
                        <td className="px-4 py-3">
                          <Badge tone={q.counted_as_verified ? 'green' : 'red'}>
                            {q.counted_as_verified ? 'Tính Verified' : 'Không tính Verified'}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] text-slate-600">
                          {q.components.completeness?.score}/{q.components.source?.score}/{q.components.coordinates?.score}/{q.components.evidence?.score}/{q.components.freshness?.score}/{q.components.status?.score}
                        </td>
                        <td className="px-4 py-3 text-rose-600">
                          {q.missing_requirements.length ? q.missing_requirements.join(', ') : 'Đầy đủ'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {tab === 'kpi' && (
            <div className="space-y-6">
              <Card className="p-4">
                <div className="flex flex-wrap items-center gap-3">
                  <span className="text-xs font-medium text-slate-500">Kỳ KPI ({version}):</span>
                  <Select value={data.kpi?.id ?? periodId} onChange={(e) => setPeriodId(e.target.value)} className="w-auto">
                    {periods.length === 0 ? <option value="">Chưa có kỳ KPI</option> : periods.map((p) => (
                      <option key={p.id} value={p.id}>{p.period_key} ({p.status})</option>
                    ))}
                  </Select>
                  {data.kpi && (
                    <Badge tone={data.kpi.status === 'closed' ? 'green' : 'amber'} dot>{data.kpi.status}</Badge>
                  )}
                </div>
              </Card>

              {!data.kpi ? (
                <Card><EmptyState icon={Award} title="Chưa có kỳ KPI cho version này" description="Nhấn 'Tính / Chốt kỳ KPI' để đánh giá bảng xếp hạng và khóa chống thưởng lặp." action={<Button icon={Plus} onClick={() => setKpiOpen(true)}>Tính kỳ KPI</Button>} /></Card>
              ) : (
                <Card className="overflow-hidden">
                  <CardHeader
                    title={`Bảng xếp hạng KPI kỳ ${data.kpi.period_key}`}
                    description={`Công thức: POI hợp lệ × hệ số chất lượng + ô mới × ${data.kpi.new_cell_weight}`}
                  />
                  <div className="overflow-x-auto">
                    <table className="min-w-full text-left text-xs">
                      <thead className="bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-4 py-3">Đội / Người đóng góp</th>
                          <th className="px-4 py-3">POI hợp lệ</th>
                          <th className="px-4 py-3">Ô mới</th>
                          <th className="px-4 py-3">Điểm POI + Ô</th>
                          <th className="px-4 py-3">Điều chỉnh</th>
                          <th className="px-4 py-3">Tổng KPI</th>
                          <th className="px-4 py-3" />
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {data.kpi.entries.map((e) => (
                          <tr key={e.id}>
                            <td className="px-4 py-3 font-semibold text-slate-900">{e.actor_key}</td>
                            <td className="px-4 py-3">{e.valid_poi_count}</td>
                            <td className="px-4 py-3">{e.new_covered_cell_count}</td>
                            <td className="px-4 py-3">{e.poi_points} + {e.cell_points}</td>
                            <td className="px-4 py-3">{e.manual_adjustment}</td>
                            <td className="px-4 py-3 font-bold text-brand-700">{e.total_points}</td>
                            <td className="px-4 py-3 text-right">
                              <Button size="sm" variant="secondary" onClick={() => { setAdjTarget(e); setAdjDelta('0') }}>Điều chỉnh</Button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}
            </div>
          )}
        </>
      )}

      <Modal open={exclOpen} onClose={() => setExclOpen(false)} title="Cập nhật điều kiện mẫu số ô H3 R9">
        <form onSubmit={(e) => void handleSaveExclusion(e)} className="space-y-4">
          <Field label="Mã ô H3 R9" required><Input value={exclCell} onChange={(e) => setExclCell(e.target.value)} required placeholder="8965b566233ffff" /></Field>
          <Field label="Trạng thái">
            <Select value={exclEligible ? 'true' : 'false'} onChange={(e) => setExclEligible(e.target.value === 'true')}>
              <option value="false">Loại khỏi mẫu số (không tính độ phủ)</option>
              <option value="true">Đưa lại vào mẫu số</option>
            </Select>
          </Field>
          <Field label="Lý do loại trừ" required><Input value={exclReason} onChange={(e) => setExclReason(e.target.value)} required placeholder="water_body / restricted_zone / river" /></Field>
          <Field label="Ghi chú"><Input value={exclNote} onChange={(e) => setExclNote(e.target.value)} /></Field>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setExclOpen(false)}>Hủy</Button>
            <Button type="submit" loading={busy === 'excl'}>Lưu quy tắc</Button>
          </div>
        </form>
      </Modal>

      <Modal open={kpiOpen} onClose={() => setKpiOpen(false)} title="Tính / Chốt kỳ KPI MapOps (M1-55)">
        <form onSubmit={(e) => void handleCreateKpi(e)} className="space-y-4">
          <Field label="Mã kỳ KPI" required><Input value={periodKey} onChange={(e) => setPeriodKey(e.target.value)} required placeholder="2026-Q4" /></Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Từ thời điểm (ISO)" required><Input value={startsAt} onChange={(e) => setStartsAt(e.target.value)} required /></Field>
            <Field label="Đến thời điểm (ISO)" required><Input value={endsAt} onChange={(e) => setEndsAt(e.target.value)} required /></Field>
          </div>
          <Field label="Trọng số ô mới (R9)"><Input type="number" step="0.5" value={cellWeight} onChange={(e) => setCellWeight(e.target.value)} /></Field>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={closePeriod} onChange={(e) => setClosePeriod(e.target.checked)} />
            Chốt kỳ & khóa chống thưởng lặp POI/Ô (closed)
          </label>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setKpiOpen(false)}>Hủy</Button>
            <Button type="submit" loading={busy === 'kpi'}>Thực hiện</Button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(adjTarget)} onClose={() => setAdjTarget(null)} title={`Điều chỉnh KPI: ${adjTarget?.actor_key}`}>
        <form onSubmit={(e) => void handleAdjustKpi(e)} className="space-y-4">
          <Field label="Điểm cộng / trừ" required><Input type="number" step="0.1" value={adjDelta} onChange={(e) => setAdjDelta(e.target.value)} required /></Field>
          <Field label="Lý do điều chỉnh (ghi audit log)" required><Input value={adjReason} onChange={(e) => setAdjReason(e.target.value)} required minLength={3} /></Field>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setAdjTarget(null)}>Hủy</Button>
            <Button type="submit" loading={busy === 'adj'}>Lưu điều chỉnh</Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
