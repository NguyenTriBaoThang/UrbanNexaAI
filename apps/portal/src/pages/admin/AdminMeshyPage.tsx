import { MeshyChat } from './MeshyChat'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Box, Map, RefreshCw } from 'lucide-react'
import { Proposal } from '../../components/agent'
import { Alert, Button, Card, EmptyState, Field, Input, PageHeader, Select, StatusBadge, Textarea } from '../../components/ui'
import { http, errorMessage } from '../../lib/api'
import { webOrigin } from '../../lib/webOrigin'
const MeshyModelPreview = lazy(() => import('./MeshyModelPreview'))

type Placement = { display_name: string; latitude: number; longitude: number; scale: number; heading: number; altitude: number; poi_id?: string }
type Job = { id: string; task_id: string | null; kind: string; status: string; progress: number; credits: number; error: string | null; published: boolean; previewed: boolean; calibration: Placement }
type Place = { id: string; name: string; latitude: number; longitude: number }
const states: Record<string, string> = { submitting: 'Đang gửi', pending: 'Đang chờ', running: 'Đang tạo', ready: 'Sẵn sàng', failed: 'Không hoàn thành', uncertain: 'Cần đối chiếu Meshy', timeout: 'Hết thời gian theo dõi' }
export function AdminMeshyPage() {
  const [previewId, setPreviewId] = useState<string | null | undefined>(undefined)
  const [jobs, setJobs] = useState<Job[]>([])
  const [places, setPlaces] = useState<Place[]>([])
  const [configured, setConfigured] = useState(false)
  const [limit, setLimit] = useState(120)
  const [used, setUsed] = useState(0)
  const [active, setActive] = useState(0)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [kind, setKind] = useState<'text' | 'image'>('text')
  const [briefReady, setBriefReady] = useState(false)
  const [prompt, setPrompt] = useState('')
  const [images, setImages] = useState<string[]>([])
  const [reading, setReading] = useState(false)
  const [confirmed, setConfirmed] = useState(false)
  const [placement, setPlacement] = useState<Placement>({ display_name: '', latitude: 10.779785, longitude: 106.699018, scale: 20, heading: 0, altitude: 0 })
  const requestKey = useRef(crypto.randomUUID())
  const [recoverIds, setRecoverIds] = useState<Record<string, string>>({})
  const [refineId, setRefineId] = useState<string | null>(null)
  const refineKeys = useRef<Record<string, string>>({})
  async function refresh() {
    const { data } = await http.get('/admin/meshy/jobs')
    setJobs(data.jobs); setConfigured(data.configured); setLimit(data.daily_limit); setUsed(data.daily_used ?? 0); setActive(data.active_jobs ?? 0); setPlaces(data.places)
  }
  useEffect(() => {
    void refresh().catch(e => setError(errorMessage(e)))
    const timer = window.setInterval(() => void refresh().catch(() => {}), 15000)
    return () => clearInterval(timer)
  }, [])
  async function run(fn: () => Promise<unknown>) {
    setBusy(true); setError(''); setNotice('')
    try { await fn(); await refresh() } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  async function readImages(files: FileList | null) {
    setError(''); setImages([]); setReading(true); setConfirmed(false); setBriefReady(false)
    try {
      const picked = Array.from(files || [])
      if (picked.length > 4 || picked.some(f => f.size > 5 * 1024 * 1024 || !['image/jpeg', 'image/png', 'image/webp'].includes(f.type))) throw new Error('Tối đa 4 ảnh JPEG/PNG/WebP, mỗi ảnh không quá 5 MB.')
      setImages(await Promise.all(picked.map(f => new Promise<string>((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result)); reader.onerror = reject; reader.readAsDataURL(f) }))))
    } catch (e) { setError(e instanceof Error ? e.message : 'Không đọc được ảnh') } finally { setReading(false) }
  }
  const cost = kind === 'text' ? 20 : 30
  const activePreview = previewId === undefined ? jobs.find(job => job.status === 'ready')?.id : previewId
  const left = Math.max(0, limit - used)
  const submit = () => run(async () => {
    const { data } = await http.post<Job>('/admin/meshy/jobs', { ...placement, kind, prompt, images: kind === 'image' ? images : [], request_key: requestKey.current, max_credits: cost })
    requestKey.current = crypto.randomUUID()
    setConfirmed(false)
    setJobs(current => [data, ...current.filter(job => job.id !== data.id)])
    setNotice(`Đã gửi. ${states[data.status] || data.status}, theo dõi ở mục Mô hình đã tạo bên dưới.`)
  })
  const act = (path: string, body?: unknown) => void run(() => http.post(`/admin/meshy/jobs/${path}`, body))
  return <div className="space-y-5">
    <PageHeader title="Tạo mô hình 3D bằng AI" description="Mô tả công trình với Gemini, duyệt bản mô tả, rồi Meshy dựng mô hình. Luôn đối chiếu với công trình thật trước khi xuất bản." />
    {!configured && <Alert tone="amber" title="Chưa có khóa Meshy" action={<Link to="/admin/integrations"><Button size="sm" variant="secondary">Mở Tích hợp & API keys</Button></Link>}>Nhập khóa trước khi gửi tạo mô hình.</Alert>}
    {error && <Alert tone="red">{error}</Alert>}
    {notice && <div role="status"><Alert tone="green">{notice}</Alert></div>}
    <div className="grid items-start gap-5 xl:grid-cols-2">
      <MeshyChat images={images} reading={reading} disabled={busy} placeName={placement.display_name} onImages={readImages}
        onInvalidate={() => { setBriefReady(false); setConfirmed(false) }}
        onBrief={brief => { setPrompt(brief.prompt); setBriefReady(brief.ready); setConfirmed(false); setKind(images.length ? 'image' : 'text'); if (!placement.display_name && brief.display_name) setPlacement(current => current.display_name ? current : ({ ...current, display_name: brief.display_name })) }} />
      <form onSubmit={e => { e.preventDefault(); void submit() }}>
        <Proposal title="Yêu cầu gửi Meshy" description={briefReady ? 'Gemini đã soạn xong. Sửa nếu cần rồi duyệt.' : 'Trao đổi với Gemini để có bản mô tả trước.'}
          actions={<>
            <label className="flex w-full items-start gap-3 text-sm"><input type="checkbox" className="mt-0.5 h-5 w-5 shrink-0" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />Tôi đồng ý gửi {kind === 'text' ? 'mô tả' : 'các ảnh đã chọn'} tới Meshy và dùng khoảng {cost} credit.</label>
            <Button type="submit" loading={busy} disabled={used + cost > limit || active >= 2 || !briefReady || !configured || !confirmed || reading || (kind === 'image' && !images.length)}>Tạo mô hình</Button>
            <span className="text-sm text-slate-500" aria-live="polite">{active >= 2 ? 'Đang có 2 mô hình được tạo. Chờ xong rồi gửi tiếp.' : `Hôm nay còn ${left} trên ${limit} credit.`}</span>
          </>}>
          {used + cost > limit && <Alert tone="amber">Mô hình này cần {cost} credit nhưng hôm nay chỉ còn {left}. Hạn mức đặt lại lúc 07:00 giờ Việt Nam.</Alert>}
          <Field label="Mô tả" hint="Gemini soạn, bạn sửa được."><Textarea rows={5} maxLength={800} required={kind === 'text'} value={prompt} onChange={e => { setPrompt(e.target.value); setConfirmed(false) }} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Cách tạo"><Select value={kind} onChange={e => { setKind(e.target.value as 'text' | 'image'); setConfirmed(false) }}><option value="text">Từ mô tả, chỉ hình khối</option><option value="image">Từ 1-4 ảnh, có màu bề mặt</option></Select></Field>
            <Field label="Địa điểm"><Select value={placement.poi_id || ''} onChange={e => { const p = places.find(x => x.id === e.target.value); setPlacement(p ? { ...placement, poi_id: p.id, display_name: p.name, latitude: p.latitude, longitude: p.longitude } : { ...placement, poi_id: undefined }) }}><option value="">Nhập vị trí thủ công</option>{places.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></Field>
          </div>
          {kind === 'image' && <p className="text-sm text-slate-600">Meshy nhận {images.length} ảnh gốc và không áp dụng phần mô tả. Muốn tạo theo mô tả, hãy chọn “Từ mô tả”.</p>}
          <Field label="Tên mô hình" required><Input required minLength={2} maxLength={120} value={placement.display_name} onChange={e => setPlacement({ ...placement, display_name: e.target.value })} /></Field>
          <details className="text-sm" onInvalidCapture={e => { e.currentTarget.open = true }}>
            <summary className="cursor-pointer font-semibold text-accent">Vị trí và kích thước trên bản đồ</summary>
            <div className="mt-3 grid gap-4 sm:grid-cols-2">
              {([['latitude', 'Vĩ độ', -90, 90], ['longitude', 'Kinh độ', -180, 180], ['scale', 'Chiều cao mô hình (m)', 0.51, 1000], ['heading', 'Hướng xoay (độ)', 0, 359.99], ['altitude', 'Độ cao nền (m)', -50, 200]] as const).map(([key, label, min, max]) => <Field key={key} label={label}><Input type="number" step="any" min={min} max={max} required value={placement[key]} onChange={e => setPlacement({ ...placement, [key]: Number(e.target.value) })} /></Field>)}
            </div>
          </details>
          <p className="text-sm text-slate-500">Meshy-6 xuất tệp GLB khoảng 30.000 mặt. Credit là ước tính, số trừ thật do Meshy quyết định.</p>
        </Proposal>
      </form>
    </div>

    <div className="flex flex-wrap items-center justify-between gap-2 pt-3"><h2 className="text-lg font-bold">Mô hình đã tạo</h2><Button variant="secondary" icon={RefreshCw} loading={busy} onClick={() => void run(refresh)}>Cập nhật</Button></div>
    {!jobs.length && <Card><EmptyState icon={Box} title="Chưa có mô hình nào" description="Mô hình đầu tiên sẽ hiện ở đây cùng tiến độ." /></Card>}
    {jobs.map(job => <Card key={job.id} className="space-y-4 p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div><h3 className="text-lg font-bold">{job.calibration.display_name}</h3><p className="text-sm text-slate-500">{job.kind === 'text' ? 'Hình khối' : 'Có màu bề mặt'}, khoảng {job.credits} credit</p><p className="break-all font-mono text-xs text-slate-500">{job.task_id || job.id}</p></div>
        <StatusBadge status={job.published ? 'published' : job.status} label={job.published ? undefined : states[job.status]} />
      </div>
      {job.progress < 100 && !['failed', 'timeout', 'uncertain'].includes(job.status) && <label className="grid gap-1.5 text-sm">Đã xong {job.progress}%<progress className="meter" max={100} value={job.progress} /></label>}
      {job.error && <Alert tone="amber">{job.error}</Alert>}
      <div className="flex flex-wrap gap-2">
        {job.status === 'ready' && <Button variant="secondary" icon={Box} aria-expanded={activePreview === job.id} onClick={() => setPreviewId(activePreview === job.id ? null : job.id)}>{activePreview === job.id ? 'Thu gọn 3D' : 'Xem 3D'}</Button>}
        {job.status === 'ready' && <a className="btn inline-flex min-h-11 items-center gap-2 rounded-lg border border-field bg-white px-4 text-sm font-semibold text-ink hover:border-accent hover:text-accent" href={`${webOrigin}/map-3d?meshyPreview=${job.id}`} target="_blank" rel="noreferrer"><Map className="h-4 w-4" />Căn vị trí trên bản đồ</a>}
        {job.status === 'ready' && job.kind === 'text' && <Button variant="secondary" disabled={busy} onClick={() => setRefineId(job.id)}>Thêm màu bề mặt</Button>}
        {job.status === 'ready' && !job.published && <Button icon={ArrowRight} disabled={busy || !job.previewed} onClick={() => act(`${job.id}/publish`)}>Xuất bản</Button>}
        {job.published && <Button variant="ghost" disabled={busy} onClick={() => act(`${job.id}/unpublish`)}>Gỡ xuất bản</Button>}
        {job.status === 'timeout' && <Button disabled={busy} onClick={() => act(`${job.id}/resume`)}>Kiểm tra tiếp, không tạo mới</Button>}
      </div>
      {job.status === 'ready' && !job.published && !job.previewed && <p className="text-sm text-slate-500">Muốn xuất bản, hãy mở “Căn vị trí trên bản đồ” và chờ mô hình tải xong.</p>}
      {activePreview === job.id && job.status === 'ready' && <Suspense fallback={<p role="status" className="rounded-lg bg-slate-50 p-8">Đang mở trình xem 3D…</p>}><MeshyModelPreview jobId={job.id} name={job.calibration.display_name} /></Suspense>}
      {job.status === 'uncertain' && <Alert tone="amber" title="Chưa rõ Meshy đã nhận yêu cầu hay chưa">
        <p>Mở bảng điều khiển Meshy, tìm đúng mô hình rồi dán mã tác vụ. Việc này không mất thêm credit.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Input className="max-w-xs" aria-label="Mã tác vụ Meshy" value={recoverIds[job.id] || ''} onChange={e => setRecoverIds({ ...recoverIds, [job.id]: e.target.value })} placeholder="Mã tác vụ từ Meshy" />
          <Button disabled={busy || !recoverIds[job.id]} onClick={() => act(`${job.id}/reconcile`, { task_id: recoverIds[job.id] })}>Gắn và tiếp tục</Button>
          <Button variant="secondary" disabled={busy} onClick={() => act(`${job.id}/reconcile`, { confirmed_not_created: true })}>Meshy không có tác vụ này</Button>
        </div>
      </Alert>}
      {refineId === job.id && <Alert title="Thêm màu bề mặt tốn khoảng 10 credit">
        <div className="mt-2 flex flex-wrap gap-2">
          <Button disabled={busy} onClick={() => void run(async () => { refineKeys.current[job.id] ||= crypto.randomUUID(); await http.post(`/admin/meshy/jobs/${job.id}/refine`, { request_key: refineKeys.current[job.id], max_credits: 10 }); setRefineId(null) })}>Tôi đồng ý, tạo màu</Button>
          <Button variant="ghost" onClick={() => setRefineId(null)}>Đóng</Button>
        </div>
      </Alert>}
    </Card>)}
  </div>
}
