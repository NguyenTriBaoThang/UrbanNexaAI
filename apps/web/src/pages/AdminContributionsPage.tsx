import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  ExternalLink,
  FileJson,
  FileSpreadsheet,
  MapPin,
  PlusCircle,
  RefreshCw,
  Search,
  Upload,
  XCircle,
} from 'lucide-react'
import { api } from '../api/client'
import { ContributePOIModal } from '../components/map/ContributePOIModal'

interface ContributionRecord {
  file_tier?: string
  table_name?: string
  area?: string
  ingest_id: string
  place_name_vi: string
  place_category_l2: string
  main_or_alley: string
  house_number?: string
  street_alley_name?: string
  main_street?: string
  street_area_vi_post2025?: string
  address_short_vi?: string
  address_text_vi_post2025?: string
  latitude: number
  longitude: number
  entrance_lat?: number | null
  entrance_lng?: number | null
  map_url?: string
  verify_status?: string
  review_note?: string
  contributor_name?: string
}

interface ContributionItem {
  id: string
  ingest_id: string
  source_row: number
  review_status: 'pending' | 'approved' | 'rejected'
  target_poi_id: string | null
  quality_flags: string[]
  created_at: string | null
  record: ContributionRecord
}

interface ContributionsResponse {
  counts: { total: number; pending: number; approved: number; rejected: number }
  items: ContributionItem[]
}

interface ImportReport {
  filename: string
  total_rows: number
  approved_promoted: number
  updated_existing: number
  rejected: number
  skipped_pending: number
  errors: string[]
  promoted_pois: Array<{ poi_id: string; name: string; ingest_id: string; is_new: boolean }>
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const dataUrl = String(reader.result || '')
      const commaIdx = dataUrl.indexOf(',')
      resolve(commaIdx >= 0 ? dataUrl.slice(commaIdx + 1) : dataUrl)
    }
    reader.onerror = () => reject(new Error('Không đọc được file.'))
    reader.readAsDataURL(file)
  })
}

export function AdminContributionsPage() {
  const [statusFilter, setStatusFilter] = useState<'all' | 'pending' | 'approved' | 'rejected'>('all')
  const [query, setQuery] = useState('')
  const [counts, setCounts] = useState({ total: 0, pending: 0, approved: 0, rejected: 0 })
  const [items, setItems] = useState<ContributionItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busyId, setBusyId] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)
  const [importReport, setImportReport] = useState<ImportReport | null>(null)
  const [contribModalOpen, setContribModalOpen] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const loadList = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const { data } = await api.get<ContributionsResponse>('/admin/poi-contributions', {
        params: { status: statusFilter, q: query.trim() || undefined },
      })
      setCounts(data.counts)
      setItems(data.items)
    } catch {
      setError('Không tải được danh sách đóng góp POI. Hãy chắc chắn bạn đang đăng nhập bằng tài khoản Admin.')
    } finally {
      setLoading(false)
    }
  }, [statusFilter, query])

  useEffect(() => {
    void loadList()
  }, [loadList])

  const triggerDownload = (format: 'xlsx' | 'csv' | 'json') => {
    const url = `/api/admin/poi-contributions/export?format=${format}&status=${statusFilter}`
    window.open(url, '_blank', 'noopener')
  }

  const handleUploadVerified = async (file: File | undefined) => {
    if (!file) return
    setUploading(true)
    setError('')
    setImportReport(null)
    try {
      const content_base64 = await fileToBase64(file)
      const { data } = await api.post<ImportReport>('/admin/poi-contributions/import-verified', {
        filename: file.name,
        content_base64,
      })
      setImportReport(data)
      await loadList()
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Không nhập được file Sheet/JSON đã kiểm duyệt.'
      setError(typeof msg === 'string' ? msg : 'File tải lên không hợp lệ.')
    } finally {
      setUploading(false)
      if (fileInputRef.current) fileInputRef.current.value = ''
    }
  }

  const handleQuickReview = async (item: ContributionItem, action: 'approve' | 'reject') => {
    setBusyId(item.id)
    setError('')
    try {
      await api.post(`/admin/poi-contributions/${item.id}/review`, {
        action,
        review_note: action === 'approve' ? 'Duyệt trực tiếp trên giao diện Admin' : 'Từ chối trên giao diện Admin',
      })
      await loadList()
    } catch {
      setError('Không cập nhật được trạng thái kiểm duyệt.')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="page-wrap space-y-6 py-6">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-4">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-muted">
            Admin Data QA · SQL Staging → JSON / Sheet Verify → Live POI
          </span>
          <h1 className="mt-1 text-2xl font-bold text-ink">Kiểm duyệt Đóng góp POI &amp; Xuất Sheet</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted">
            Xuất toàn bộ POI người dùng đóng góp ra <strong>JSON</strong> hoặc <strong>Excel / Google Sheets (.xlsx, .csv)</strong> đúng chuẩn cột xanh–vàng, kiểm chứng tọa độ &amp; địa chỉ 2025 rồi tải ngược lại để đưa lên bản đồ.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setContribModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-plate px-4 py-2 text-sm font-semibold text-plate-ink shadow hover:opacity-95"
          >
            <PlusCircle size={16} />
            Thêm đóng góp thử
          </button>
          <Link to="/map" className="rounded-xl border border-line bg-paper px-4 py-2 text-sm font-semibold text-ink hover:bg-sheet">
            Về Bản đồ
          </Link>
        </div>
      </header>

      {/* KPI summary */}
      <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: 'Tổng đóng góp', val: counts.total, tone: 'text-ink' },
          { label: 'Chờ Admin Verify', val: counts.pending, tone: 'text-amber-600' },
          { label: 'Đã duyệt lên App', val: counts.approved, tone: 'text-emerald-600' },
          { label: 'Đã từ chối', val: counts.rejected, tone: 'text-red-600' },
        ].map((card) => (
          <div key={card.label} className="rounded-2xl border border-line bg-sheet p-4 shadow-sm">
            <div className="text-xs font-semibold text-muted">{card.label}</div>
            <div className={`mt-1 text-2xl font-bold ${card.tone}`}>{card.val}</div>
          </div>
        ))}
      </section>

      {/* Export / Import Sheet Workflow Panel */}
      <section className="rounded-2xl border border-line bg-sheet p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-bold text-ink">Xuất file Verify &amp; Nhập lại vào Ứng dụng</h2>
            <p className="mt-0.5 text-xs text-muted">
              Trong file Excel/CSV/JSON xuất ra, sửa cột <code>verify_status</code> thành <code>approved</code> (duyệt lên bản đồ) hoặc <code>rejected</code> (từ chối), sau đó tải lên lại ở nút bên phải.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => triggerDownload('xlsx')}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-700 px-3.5 py-2 text-xs font-bold text-white shadow hover:bg-emerald-800"
            >
              <FileSpreadsheet size={15} />
              Xuất Excel Sheet (.xlsx)
            </button>
            <button
              type="button"
              onClick={() => triggerDownload('csv')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-paper px-3.5 py-2 text-xs font-semibold text-ink hover:bg-sheet"
            >
              <Download size={15} />
              Xuất CSV (Google Sheets)
            </button>
            <button
              type="button"
              onClick={() => triggerDownload('json')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-paper px-3.5 py-2 text-xs font-semibold text-ink hover:bg-sheet"
            >
              <FileJson size={15} />
              Xuất JSON
            </button>

            <input
              ref={fileInputRef}
              type="file"
              accept=".xlsx,.csv,.json"
              className="hidden"
              onChange={(e) => void handleUploadVerified(e.target.files?.[0])}
            />
            <button
              type="button"
              disabled={uploading}
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-plate px-4 py-2 text-xs font-bold text-plate-ink shadow hover:opacity-95 disabled:opacity-60"
            >
              <Upload size={15} />
              {uploading ? 'Đang nạp Sheet…' : 'Tải lên Sheet / JSON đã Verify'}
            </button>
          </div>
        </div>

        {importReport && (
          <div className="mt-4 rounded-xl border border-emerald-600/35 bg-emerald-600/10 p-4 text-xs text-ink">
            <div className="font-bold text-emerald-700 dark:text-emerald-400">
              Hoàn tất nhập file {importReport.filename} ({importReport.total_rows} dòng)
            </div>
            <div className="mt-1 flex flex-wrap gap-4">
              <span>• Duyệt mới lên bản đồ: <strong>{importReport.approved_promoted}</strong></span>
              <span>• Cập nhật POI cũ: <strong>{importReport.updated_existing}</strong></span>
              <span>• Từ chối: <strong>{importReport.rejected}</strong></span>
              <span>• Giữ chờ duyệt: <strong>{importReport.skipped_pending}</strong></span>
            </div>
            {importReport.promoted_pois.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-2">
                {importReport.promoted_pois.map((p) => (
                  <Link
                    key={p.poi_id}
                    to={`/places/${p.poi_id}`}
                    className="inline-flex items-center gap-1 rounded-lg border border-emerald-600/40 bg-sheet px-2.5 py-1 font-semibold text-ink hover:bg-paper"
                  >
                    <MapPin size={12} />
                    {p.name}
                  </Link>
                ))}
              </div>
            )}
            {importReport.errors.length > 0 && (
              <ul className="mt-2 list-disc pl-5 text-red-700 dark:text-red-300">
                {importReport.errors.map((er, i) => (
                  <li key={i}>{er}</li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>

      {error && (
        <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
          {error}
        </div>
      )}

      {/* Filter & Table */}
      <section className="rounded-2xl border border-line bg-sheet shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4">
          <div className="flex flex-wrap items-center gap-1.5">
            {(
              [
                ['all', `Tất cả (${counts.total})`],
                ['pending', `Chờ duyệt (${counts.pending})`],
                ['approved', `Đã duyệt (${counts.approved})`],
                ['rejected', `Từ chối (${counts.rejected})`],
              ] as const
            ).map(([val, label]) => (
              <button
                key={val}
                type="button"
                onClick={() => setStatusFilter(val)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  statusFilter === val ? 'bg-plate text-plate-ink' : 'bg-paper text-ink hover:bg-sheet'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <label className="relative flex items-center">
              <Search size={14} className="pointer-events-none absolute left-2.5 text-muted" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Tìm tên quán, đường, ingest_id…"
                className="rounded-lg border border-line bg-paper py-1.5 pl-8 pr-3 text-xs text-ink"
              />
            </label>
            <button
              type="button"
              onClick={() => void loadList()}
              className="rounded-lg border border-line bg-paper p-1.5 text-ink hover:bg-sheet"
              title="Tải lại"
            >
              <RefreshCw size={15} />
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          {loading ? (
            <div className="p-8 text-center text-sm text-muted">Đang tải danh sách đóng góp POI…</div>
          ) : items.length === 0 ? (
            <div className="p-10 text-center text-sm text-muted">
              Chưa có bản ghi đóng góp POI nào khớp bộ lọc. Hãy thử bấm <strong>“Thêm đóng góp thử”</strong> ở góc trên hoặc nút <strong>“+ Đóng góp POI”</strong> ngoài bản đồ.
            </div>
          ) : (
            <table className="w-full min-w-[920px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-line bg-paper text-[11px] uppercase tracking-wider text-muted">
                  <th className="px-4 py-3">Mã ingest_id</th>
                  <th className="px-4 py-3">Địa điểm &amp; Phân loại</th>
                  <th className="px-4 py-3">Địa chỉ &amp; Vị trí đường</th>
                  <th className="px-4 py-3">Tọa độ / Cổng vào</th>
                  <th className="px-4 py-3">Trạng thái</th>
                  <th className="px-4 py-3 text-right">Thao tác nhanh</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {items.map((item) => {
                  const rec = item.record
                  const hasDup = item.quality_flags.some((f) => f.startsWith('possible_duplicate:'))
                  return (
                    <tr key={item.id} className="hover:bg-paper/50">
                      <td className="px-4 py-3 font-mono text-[11px] text-muted">{item.ingest_id}</td>
                      <td className="px-4 py-3">
                        <div className="font-bold text-ink">{rec.place_name_vi}</div>
                        <div className="mt-0.5 text-muted">{rec.place_category_l2}</div>
                        {hasDup && (
                          <div className="mt-1 inline-flex items-center gap-1 rounded bg-amber-500/15 px-1.5 py-0.5 text-[11px] font-semibold text-amber-700 dark:text-amber-300">
                            <AlertTriangle size={11} />
                            Có thể trùng POI cũ
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <div className="text-ink">{rec.address_text_vi_post2025 || rec.address_short_vi}</div>
                        <div className="mt-1 flex flex-wrap gap-1.5">
                          <span className="rounded bg-paper px-1.5 py-0.5 text-[11px] font-semibold text-ink">
                            {rec.main_or_alley === 'alley' ? 'Trong hẻm' : 'Mặt tiền'}
                          </span>
                          {rec.area && <span className="text-[11px] text-muted">· {rec.area}</span>}
                        </div>
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px]">
                        <div>
                          {Number(rec.latitude).toFixed(5)}, {Number(rec.longitude).toFixed(5)}
                        </div>
                        {rec.entrance_lat != null && rec.entrance_lng != null && (
                          <div className="mt-0.5 text-emerald-700 dark:text-emerald-400">
                            Cổng: {Number(rec.entrance_lat).toFixed(5)}, {Number(rec.entrance_lng).toFixed(5)}
                          </div>
                        )}
                        {rec.map_url && (
                          <a
                            href={rec.map_url}
                            target="_blank"
                            rel="noreferrer"
                            className="mt-1 inline-flex items-center gap-1 font-sans text-[11px] font-semibold text-plate hover:underline"
                          >
                            Soi trên bản đồ <ExternalLink size={11} />
                          </a>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        {item.review_status === 'approved' ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-1 font-semibold text-emerald-700 dark:text-emerald-300">
                            <CheckCircle2 size={12} /> Đã lên App
                          </span>
                        ) : item.review_status === 'rejected' ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-red-500/15 px-2.5 py-1 font-semibold text-red-700 dark:text-red-300">
                            <XCircle size={12} /> Từ chối
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2.5 py-1 font-semibold text-amber-700 dark:text-amber-300">
                            Chờ duyệt
                          </span>
                        )}
                        {item.target_poi_id && (
                          <div className="mt-1">
                            <Link to={`/places/${item.target_poi_id}`} className="text-[11px] font-semibold text-plate hover:underline">
                              Xem trang POI →
                            </Link>
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {item.review_status !== 'approved' && (
                            <button
                              type="button"
                              disabled={busyId === item.id}
                              onClick={() => void handleQuickReview(item, 'approve')}
                              className="rounded-lg bg-emerald-700 px-2.5 py-1.5 font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
                            >
                              Duyệt lên App
                            </button>
                          )}
                          {item.review_status !== 'rejected' && (
                            <button
                              type="button"
                              disabled={busyId === item.id}
                              onClick={() => void handleQuickReview(item, 'reject')}
                              className="rounded-lg border border-line bg-paper px-2.5 py-1.5 font-semibold text-ink hover:bg-sheet disabled:opacity-60"
                            >
                              Từ chối
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
        </div>
      </section>

      <ContributePOIModal
        open={contribModalOpen}
        onClose={() => setContribModalOpen(false)}
        onSubmitted={() => void loadList()}
      />
    </div>
  )
}
