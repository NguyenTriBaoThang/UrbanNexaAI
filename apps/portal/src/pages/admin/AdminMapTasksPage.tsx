import { useCallback, useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  AlertTriangle, CheckCircle2, ClipboardCheck, ClipboardList, GitPullRequest, Plus, RefreshCw, ShieldAlert, Upload,
} from 'lucide-react'
import {
  Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Input, Modal, PageHeader, Select, Spinner, Textarea, useToast,
} from '../../components/ui'
import { errorMessage } from '../../lib/api'
import { formatDateTime } from '../../lib/format'
import {
  adminMapOpsApi,
  type AdminUnitTreeNode,
  type BoundaryManifestItem,
  type MapStagingRowItem,
  type MapWorkPackageDetail,
  type MapWorkPackageItem,
} from '../../lib/adminMapOps'

const PKG_STATUS_LABEL: Record<string, [string, 'green' | 'amber' | 'red' | 'gray' | 'brand']> = {
  open: ['Mở', 'brand'],
  in_progress: ['Đang thực hiện', 'amber'],
  in_review: ['Chờ nghiệm thu', 'brand'],
  disputed: ['Tranh chấp biên', 'red'],
  completed: ['Hoàn tất', 'green'],
  cancelled: ['Đã hủy', 'gray'],
}

const SAMPLE_CSV = [
  'external_id,name,category,address,latitude,longitude,source_url,collector_note',
  'survey-saigon-01,Cà phê Vỉa hè Lam Sơn,coffee,18 Công trường Lam Sơn,10.7769,106.7032,https://urbannexa.ai/sources/cafe-lam-son,Thu thập thực địa đợt 1',
  'survey-bad-coord,Điểm sai tọa độ,food,Không rõ,999.0,106.70,http://not-https.example,Lỗi kiểm tra đầu vào',
].join('\n')

function flattenUnits(nodes: AdminUnitTreeNode[]): AdminUnitTreeNode[] {
  const out: AdminUnitTreeNode[] = []
  for (const n of nodes) {
    out.push(n)
    out.push(...flattenUnits(n.children))
  }
  return out
}

export function AdminMapTasksPage() {
  const toast = useToast()
  const [searchParams] = useSearchParams()
  const fileRef = useRef<HTMLInputElement>(null)

  const [manifests, setManifests] = useState<BoundaryManifestItem[]>([])
  const [versionFilter, setVersionFilter] = useState(searchParams.get('version') || '')
  const [packages, setPackages] = useState<MapWorkPackageItem[] | null>(null)
  const [selectedPkgId, setSelectedPkgId] = useState('')
  const [detail, setDetail] = useState<MapWorkPackageDetail | null>(null)
  const [units, setUnits] = useState<AdminUnitTreeNode[]>([])

  // Create package modal
  const [createOpen, setCreateOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [pkgVersion, setPkgVersion] = useState(searchParams.get('version') || '2025.07')
  const [scopeType, setScopeType] = useState<'cell_cluster' | 'cell_unit_intersection'>('cell_cluster')
  const [unitId, setUnitId] = useState('')
  const [cellsText, setCellsText] = useState(searchParams.get('cell') || '')
  const [ownerTeam, setOwnerTeam] = useState('')
  const [pkgNotes, setPkgNotes] = useState('')

  // Reassign / Dispute modals
  const [reassignOpen, setReassignOpen] = useState(false)
  const [reassignTeam, setReassignTeam] = useState('')
  const [reassignNote, setReassignNote] = useState('')
  const [disputeOpen, setDisputeOpen] = useState(false)
  const [disputeNote, setDisputeNote] = useState('')

  // Staging import state
  const [stagingText, setStagingText] = useState('')
  const [stagingFormat, setStagingFormat] = useState<'csv' | 'geojson'>('csv')
  const [sourceName, setSourceName] = useState('survey_import.csv')
  const [importErrors, setImportErrors] = useState<Array<{ row_number: number; external_key: string; errors: string[] }>>([])

  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')

  const loadBase = useCallback(async () => {
    try {
      const m = await adminMapOpsApi.manifests()
      setManifests(m)
      if (!pkgVersion && m.length) {
        const pub = m.find((x) => x.status === 'published') ?? m[0]
        setPkgVersion(pub.version)
      }
    } catch {
      // ignore if empty
    }
  }, [pkgVersion])

  const loadPackages = useCallback(async () => {
    setError('')
    try {
      const rows = await adminMapOpsApi.workPackages(versionFilter ? { version: versionFilter } : undefined)
      setPackages(rows)
      if (rows.length && (!selectedPkgId || !rows.some((r) => r.id === selectedPkgId))) {
        setSelectedPkgId(rows[0].id)
      }
    } catch (err) {
      setError(errorMessage(err))
      setPackages([])
    }
  }, [versionFilter, selectedPkgId])

  const loadDetail = useCallback(async () => {
    if (!selectedPkgId) {
      setDetail(null)
      return
    }
    try {
      const d = await adminMapOpsApi.workPackageDetail(selectedPkgId)
      setDetail(d)
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }, [selectedPkgId, toast])

  useEffect(() => {
    void loadBase()
  }, [loadBase])

  useEffect(() => {
    void loadPackages()
  }, [loadPackages])

  useEffect(() => {
    void loadDetail()
  }, [loadDetail])

  useEffect(() => {
    if (!pkgVersion) return
    adminMapOpsApi.unitsTree(pkgVersion).then((r) => setUnits(flattenUnits(r.items))).catch(() => setUnits([]))
  }, [pkgVersion])

  useEffect(() => {
    if (searchParams.get('cell')) {
      setCreateOpen(true)
    }
  }, [searchParams])

  async function handleCreatePackage(event: FormEvent) {
    event.preventDefault()
    const cellIds = cellsText.split(/[\s,;]+/).map((s) => s.trim()).filter(Boolean)
    if (!cellIds.length) {
      toast.error('Cần ít nhất 1 mã ô H3.')
      return
    }
    setBusy('create')
    try {
      const created = await adminMapOpsApi.createWorkPackage({
        title,
        boundary_version: pkgVersion,
        scope_type: scopeType,
        unit_id: scopeType === 'cell_unit_intersection' ? unitId : null,
        cell_ids: cellIds,
        owner_team: ownerTeam,
        notes: pkgNotes,
      })
      toast.success('Đã giao gói việc mới & khóa phạm vi chồng lấn.')
      setCreateOpen(false)
      setTitle('')
      setOwnerTeam('')
      setPkgNotes('')
      await loadPackages()
      setSelectedPkgId(created.id)
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleReassign(event: FormEvent) {
    event.preventDefault()
    if (!detail) return
    setBusy('reassign')
    try {
      await adminMapOpsApi.reassignWorkPackage(detail.id, { owner_team: reassignTeam, note: reassignNote })
      toast.success('Đã tái giao gói việc kèm nhật ký lịch sử.')
      setReassignOpen(false)
      setReassignTeam('')
      setReassignNote('')
      await loadPackages()
      await loadDetail()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleDispute(action: 'open' | 'resolve') {
    if (!detail) return
    if (!disputeNote.trim()) {
      toast.error('Vui lòng nhập lý do tranh chấp / xử lý.')
      return
    }
    setBusy('dispute')
    try {
      await adminMapOpsApi.disputeWorkPackage(detail.id, {
        action,
        note: disputeNote.trim(),
        resolved_status: 'in_review',
      })
      toast.success(action === 'open' ? 'Đã mở tranh chấp biên.' : 'Đã giải quyết tranh chấp biên.')
      setDisputeOpen(false)
      setDisputeNote('')
      await loadPackages()
      await loadDetail()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleFileSelect(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (!file) return
    const text = await file.text()
    setStagingText(text)
    setSourceName(file.name)
    setStagingFormat(file.name.toLowerCase().endsWith('.geojson') || file.name.toLowerCase().endsWith('.json') ? 'geojson' : 'csv')
    event.target.value = ''
  }

  async function handleImportStaging() {
    if (!detail || !stagingText.trim()) {
      toast.error('Hãy chọn file hoặc dán nội dung CSV/GeoJSON trước khi import.')
      return
    }
    setBusy('import')
    setImportErrors([])
    try {
      const res = await adminMapOpsApi.importPackageStaging(detail.id, {
        format: stagingFormat,
        source_name: sourceName.trim() || `staging.${stagingFormat}`,
        raw_text: stagingText,
      })
      setImportErrors(res.row_errors)
      toast.success(
        `Import xong: ${res.imported_count} mới, ${res.updated_count} cập nhật, ${res.skipped_duplicate_count} trùng bỏ qua, ${res.invalid_count} dòng lỗi.`,
      )
      await loadPackages()
      await loadDetail()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleReviewRow(row: MapStagingRowItem, decision: 'approve_new' | 'approve_update' | 'reject') {
    if (!detail) return
    setBusy(row.id)
    try {
      await adminMapOpsApi.reviewStagingRow(detail.id, row.id, {
        decision,
        note: decision === 'reject' ? 'Từ chối khi duyệt staging MapOps' : 'Xác nhận đạt kiểm duyệt staging',
      })
      toast.success('Đã cập nhật trạng thái dòng staging.')
      await loadDetail()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  async function handleCompletePackage() {
    if (!detail) return
    setBusy('complete')
    try {
      await adminMapOpsApi.completeWorkPackage(detail.id, 'Nghiệm thu gói việc từ Portal MapOps')
      toast.success('Đã nghiệm thu gói việc, chuyển POI sang hàng chờ duyệt và mở khóa phạm vi ô H3.')
      await loadPackages()
      await loadDetail()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  if (packages === null) return <Spinner />

  return (
    <div className="space-y-6">
      <PageHeader
        title="Gói việc MapOps & Staging theo Ô/Địa bàn"
        description="Phân công cụm ô H3 hoặc giao cắt ô–địa bàn (chống nhận trùng), xử lý tranh chấp biên và nhập CSV/GeoJSON vào staging có diff trước/sau."
        actions={
          <div className="flex gap-2">
            <Select value={versionFilter} onChange={(e) => setVersionFilter(e.target.value)} className="w-auto">
              <option value="">Tất cả phiên bản</option>
              {manifests.map((m) => <option key={m.version} value={m.version}>{m.version}</option>)}
            </Select>
            <Button icon={Plus} onClick={() => setCreateOpen(true)}>Tạo gói việc</Button>
          </div>
        }
      />

      {error && <Alert tone="red">{error}</Alert>}

      {packages.length === 0 ? (
        <Card>
          <EmptyState
            icon={ClipboardList}
            title="Chưa có gói việc MapOps"
            description="Tạo gói việc theo cụm ô H3 R9 hoặc phần giao cắt giữa ô H3 và đơn vị hành chính để phân công tổ khảo sát."
            action={<Button icon={Plus} onClick={() => setCreateOpen(true)}>Tạo gói việc đầu tiên</Button>}
          />
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[360px_minmax(0,1fr)]">
          <Card className="overflow-hidden">
            <CardHeader title={`Danh sách gói việc (${packages.length})`} />
            <div className="max-h-[680px] divide-y divide-slate-100 overflow-y-auto">
              {packages.map((pkg) => {
                const [lbl, tone] = PKG_STATUS_LABEL[pkg.status] ?? [pkg.status, 'gray' as const]
                const active = pkg.id === selectedPkgId
                return (
                  <button
                    key={pkg.id}
                    type="button"
                    onClick={() => { setSelectedPkgId(pkg.id); setImportErrors([]) }}
                    className={`w-full px-4 py-3 text-left transition ${active ? 'bg-brand-50/70' : 'hover:bg-slate-50'}`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="font-semibold text-slate-900">{pkg.title}</p>
                      <Badge tone={tone} dot>{lbl}</Badge>
                    </div>
                    <p className="mt-1 text-xs text-slate-600">
                      Đội: <strong>{pkg.owner_team}</strong> · {pkg.boundary_version}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      {pkg.scope_type === 'cell_unit_intersection' ? `Giao cắt (${pkg.unit_name || pkg.unit_code})` : 'Cụm ô H3'} · {pkg.cell_ids.length} ô
                    </p>
                  </button>
                )
              })}
            </div>
          </Card>

          {detail && (
            <div className="space-y-6">
              <Card>
                <CardHeader
                  title={detail.title}
                  description={`Đội phụ trách: ${detail.owner_team} · Version ${detail.boundary_version} · Ô: ${detail.cell_ids.join(', ')}`}
                  actions={
                    <div className="flex flex-wrap gap-2">
                      {detail.status !== 'completed' && detail.status !== 'cancelled' && (
                        <>
                          <Button size="sm" variant="secondary" icon={RefreshCw} onClick={() => { setReassignTeam(detail.owner_team); setReassignOpen(true) }}>
                            Tái giao
                          </Button>
                          <Button size="sm" variant="secondary" icon={ShieldAlert} onClick={() => setDisputeOpen(true)}>
                            {detail.status === 'disputed' ? 'Giải quyết tranh chấp' : 'Tranh chấp biên'}
                          </Button>
                          <Button size="sm" icon={ClipboardCheck} loading={busy === 'complete'} onClick={() => void handleCompletePackage()}>
                            Nghiệm thu gói
                          </Button>
                        </>
                      )}
                    </div>
                  }
                />
                {detail.dispute_note && (
                  <div className="p-4">
                    <Alert tone={detail.status === 'disputed' ? 'red' : 'amber'} title="Ghi chú tranh chấp ranh giới">
                      {detail.dispute_note}
                    </Alert>
                  </div>
                )}
              </Card>

              {detail.status !== 'completed' && detail.status !== 'cancelled' && (
                <Card>
                  <CardHeader
                    title="Import CSV / GeoJSON vào Staging (M1-52)"
                    description="Giữ nguyên mọi cột nguồn, tự kiểm tra lỗi từng dòng, chống trùng khi import lại và chỉ tạo diff trước/sau (không ghi đè POI thật)."
                  />
                  <div className="space-y-3 p-5">
                    <div className="flex flex-wrap items-center gap-3">
                      <Button variant="secondary" icon={Upload} onClick={() => fileRef.current?.click()}>Chọn file CSV / GeoJSON</Button>
                      <input ref={fileRef} type="file" accept=".csv,.geojson,.json" onChange={(e) => void handleFileSelect(e)} hidden />
                      <Button variant="ghost" onClick={() => { setStagingFormat('csv'); setSourceName('sample_survey.csv'); setStagingText(SAMPLE_CSV) }}>
                        Nạp mẫu CSV
                      </Button>
                      <Select value={stagingFormat} onChange={(e) => setStagingFormat(e.target.value as 'csv' | 'geojson')} className="w-auto">
                        <option value="csv">CSV</option>
                        <option value="geojson">GeoJSON</option>
                      </Select>
                      <Input value={sourceName} onChange={(e) => setSourceName(e.target.value)} placeholder="Tên file nguồn…" className="max-w-xs" />
                    </div>
                    <Textarea
                      value={stagingText}
                      onChange={(e) => setStagingText(e.target.value)}
                      placeholder="Dán nội dung CSV (có header name, latitude, longitude...) hoặc GeoJSON FeatureCollection…"
                      className="font-mono text-xs"
                    />
                    <div className="flex justify-end">
                      <Button icon={Upload} loading={busy === 'import'} onClick={() => void handleImportStaging()}>
                        Import vào Staging
                      </Button>
                    </div>
                    {importErrors.length > 0 && (
                      <Alert tone="amber" title={`Phát hiện ${importErrors.length} dòng lỗi (không chặn các dòng hợp lệ)`}>
                        <ul className="list-disc pl-4 text-xs">
                          {importErrors.map((err) => (
                            <li key={`${err.row_number}-${err.external_key}`}>
                              Dòng {err.row_number} (<code>{err.external_key}</code>): {err.errors.join(' · ')}
                            </li>
                          ))}
                        </ul>
                      </Alert>
                    )}
                  </div>
                </Card>
              )}

              <Card className="overflow-hidden">
                <CardHeader
                  title={`Bảng đối chiếu Staging (${detail.staging_rows.length} dòng)`}
                  description="Kiểm tra diff trước/sau với catalog hiện có trước khi nghiệm thu gói."
                />
                {detail.staging_rows.length === 0 ? (
                  <EmptyState icon={GitPullRequest} title="Chưa có dữ liệu staging" description="Import CSV hoặc GeoJSON gắn với gói việc này để đối chiếu và duyệt." />
                ) : (
                  <div className="divide-y divide-slate-100">
                    {detail.staging_rows.map((row) => (
                      <div key={row.id} className="space-y-2 p-4 text-sm">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-xs text-slate-500">#{row.row_number}</span>
                            <span className="font-semibold text-slate-900">{String(row.normalized_fields.name || '—')}</span>
                            <Badge tone={row.diff_summary.mode === 'update_existing' ? 'brand' : 'green'}>
                              {row.diff_summary.mode === 'update_existing' ? 'Cập nhật POI có sẵn' : 'Thêm POI mới'}
                            </Badge>
                            {!row.in_package_scope && (
                              <Badge tone="amber"><AlertTriangle className="h-3 w-3" /> Ngoài phạm vi gói</Badge>
                            )}
                            <Badge tone={row.status === 'invalid' || row.status === 'rejected' ? 'red' : row.status === 'accepted_into_catalog' ? 'green' : 'amber'}>
                              {row.status}
                            </Badge>
                          </div>
                          {row.status === 'pending_review' && (
                            <div className="flex gap-2">
                              {row.diff_summary.mode === 'update_existing' ? (
                                <Button size="sm" loading={busy === row.id} onClick={() => void handleReviewRow(row, 'approve_update')}>
                                  Duyệt cập nhật
                                </Button>
                              ) : (
                                <Button size="sm" loading={busy === row.id} onClick={() => void handleReviewRow(row, 'approve_new')}>
                                  Duyệt mới
                                </Button>
                              )}
                              <Button size="sm" variant="ghost" loading={busy === row.id} onClick={() => void handleReviewRow(row, 'reject')}>
                                Từ chối
                              </Button>
                            </div>
                          )}
                        </div>

                        {row.validation_errors.length > 0 && (
                          <p className="text-xs text-rose-600">Lỗi: {row.validation_errors.join(' · ')}</p>
                        )}

                        {row.diff_summary.changed_fields.length > 0 && (
                          <div className="grid gap-1.5 rounded-lg bg-slate-50 p-2.5 text-xs">
                            {row.diff_summary.changed_fields.map((field) => {
                              const diff = row.diff_summary.fields[field]
                              return (
                                <div key={field} className="flex flex-wrap gap-2">
                                  <span className="w-24 font-medium text-slate-500">{field}:</span>
                                  <span className="text-rose-600 line-through">{String(diff?.before ?? '∅')}</span>
                                  <span>→</span>
                                  <span className="font-medium text-emerald-700">{String(diff?.after ?? '—')}</span>
                                </div>
                              )
                            })}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </Card>

              <Card>
                <CardHeader title="Nhật ký phân công & tranh chấp" />
                <div className="divide-y divide-slate-100 px-5">
                  {detail.events.map((ev) => (
                    <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs">
                      <div className="flex items-center gap-2">
                        <CheckCircle2 className="h-3.5 w-3.5 text-slate-400" />
                        <Badge tone="gray">{ev.event_type}</Badge>
                        <span className="text-slate-700">{ev.note}</span>
                        {ev.from_owner && ev.to_owner && ev.from_owner !== ev.to_owner && (
                          <span className="text-slate-500">({ev.from_owner} → {ev.to_owner})</span>
                        )}
                      </div>
                      <span className="text-slate-400">{formatDateTime(ev.created_at)}</span>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          )}
        </div>
      )}

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Giao gói việc MapOps mới (M1-51)" description="Hệ thống khóa trùng phạm vi để hai nhóm không nhận trùng cụm ô hoặc phần giao ô–địa bàn đang mở.">
        <form onSubmit={(e) => void handleCreatePackage(e)} className="space-y-4">
          <Field label="Tên gói việc" required>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} required placeholder="VD: Khảo sát ô biên Bến Thành đợt 1" />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Phiên bản địa giới" required>
              <Select value={pkgVersion} onChange={(e) => setPkgVersion(e.target.value)}>
                {(manifests.length ? manifests : [{ version: '2025.07', status: 'published' }]).map((m) => (
                  <option key={m.version} value={m.version}>{m.version}</option>
                ))}
              </Select>
            </Field>
            <Field label="Kiểu phạm vi" required>
              <Select value={scopeType} onChange={(e) => setScopeType(e.target.value as 'cell_cluster' | 'cell_unit_intersection')}>
                <option value="cell_cluster">Cụm ô H3 (Khóa cả ô)</option>
                <option value="cell_unit_intersection">Giao cắt Ô H3 – Địa bàn</option>
              </Select>
            </Field>
          </div>
          {scopeType === 'cell_unit_intersection' && (
            <Field label="Đơn vị hành chính" required>
              <Select value={unitId} onChange={(e) => setUnitId(e.target.value)} required>
                <option value="">Chọn đơn vị…</option>
                {units.map((u) => <option key={u.id} value={u.id}>{u.code} · {u.name}</option>)}
              </Select>
            </Field>
          )}
          <Field label="Danh sách mã ô H3 (cách nhau bởi dấu phẩy hoặc khoảng trắng)" required>
            <Input value={cellsText} onChange={(e) => setCellsText(e.target.value)} required placeholder="8965b566233ffff" />
          </Field>
          <Field label="Nhóm / người phụ trách (owner_team)" required>
            <Input value={ownerTeam} onChange={(e) => setOwnerTeam(e.target.value)} required placeholder="team-field-01" />
          </Field>
          <Field label="Ghi chú giao việc">
            <Textarea value={pkgNotes} onChange={(e) => setPkgNotes(e.target.value)} placeholder="Mục tiêu thu thập POI, rà cổng vào..." />
          </Field>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setCreateOpen(false)}>Hủy</Button>
            <Button type="submit" loading={busy === 'create'}>Giao gói việc</Button>
          </div>
        </form>
      </Modal>

      <Modal open={reassignOpen} onClose={() => setReassignOpen(false)} title="Tái giao gói việc">
        <form onSubmit={(e) => void handleReassign(e)} className="space-y-4">
          <Field label="Đội / người nhận mới" required>
            <Input value={reassignTeam} onChange={(e) => setReassignTeam(e.target.value)} required />
          </Field>
          <Field label="Lý do tái giao" required>
            <Textarea value={reassignNote} onChange={(e) => setReassignNote(e.target.value)} required placeholder="Nhập lý do để ghi audit log…" />
          </Field>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setReassignOpen(false)}>Hủy</Button>
            <Button type="submit" loading={busy === 'reassign'}>Xác nhận tái giao</Button>
          </div>
        </form>
      </Modal>

      <Modal open={disputeOpen} onClose={() => setDisputeOpen(false)} title="Xử lý tranh chấp biên">
        <div className="space-y-4">
          <Field label="Nội dung tranh chấp hoặc kết luận xử lý" required>
            <Textarea value={disputeNote} onChange={(e) => setDisputeNote(e.target.value)} placeholder="Mô tả ranh giới đang tranh chấp hoặc quyết định phân công lại..." />
          </Field>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setDisputeOpen(false)}>Đóng</Button>
            {detail?.status === 'disputed' ? (
              <Button loading={busy === 'dispute'} onClick={() => void handleDispute('resolve')}>Giải quyết tranh chấp</Button>
            ) : (
              <Button variant="danger" loading={busy === 'dispute'} onClick={() => void handleDispute('open')}>Mở tranh chấp</Button>
            )}
          </div>
        </div>
      </Modal>
    </div>
  )
}
