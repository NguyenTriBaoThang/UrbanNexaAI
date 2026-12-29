import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Check, EyeOff, FileText, ImagePlus, Layers, Pencil, Plus, Trash2, X } from 'lucide-react'
import {
  Alert, Badge, Button, Card, CardHeader, EmptyState, Field, IconButton, Input, Modal, PageHeader, Select, Spinner, StatusBadge, Tabs, Textarea, Toggle, useToast,
} from '../../components/ui'
import { adminApi, errorMessage } from '../../lib/api'
import { formatDate, formatDateTime, formatMoney, isSafeHttpsUrl } from '../../lib/format'
import type { AdminPlace, Article, Banner, Collection, FactValue, ModerationQueue } from '../../lib/types'

type Tab = 'review' | 'banners' | 'articles' | 'collections'

export function AdminContentPage() {
  const [params, setParams] = useSearchParams()
  const tab = (params.get('tab') ?? 'review') as Tab
  return (
    <>
      <PageHeader title="Nội dung" description="Kiểm duyệt nội dung từ đối tác và quản lý nội dung hiển thị trên website." />
      <div className="mb-6">
        <Tabs value={tab} onChange={(value) => setParams({ tab: value })} items={[
          { value: 'review', label: 'Kiểm duyệt' }, { value: 'banners', label: 'Banner trang chủ' },
          { value: 'articles', label: 'Bài viết & Cẩm nang' }, { value: 'collections', label: 'Bộ sưu tập' },
        ]} />
      </div>
      {tab === 'review' && <ReviewQueue />}
      {tab === 'banners' && <Banners />}
      {tab === 'articles' && <Articles />}
      {tab === 'collections' && <Collections />}
    </>
  )
}

/* ---------- Moderation (live API) ---------- */

function ReviewQueue() {
  const toast = useToast()
  const [status, setStatus] = useState('pending')
  const [queue, setQueue] = useState<ModerationQueue | null>(null)
  const [partners, setPartners] = useState<Record<string, string>>({})
  useEffect(() => { adminApi.providers({ limit: 500, offset: 0 }).then((page) => setPartners(Object.fromEntries(page.items.map((p) => [p.id, p.name])))).catch(() => undefined) }, [])
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [progress, setProgress] = useState<number | null>(null)
  const [failed, setFailed] = useState<Record<string, string>>({})
  const load = useCallback(() => { setQueue(null); setPicked(new Set()); adminApi.moderation(status).then(setQueue).catch((err) => { toast.error(errorMessage(err)); setQueue({ pois: [], experiences: [], evidence: [] }) }) }, [status]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(load, [load])

  // ponytail: one request per source, so each keeps its own checks and audit entry; add a batch route if lists reach the thousands
  const approvePicked = async () => {
    const errors: Record<string, string> = {}
    let done = 0
    for (const id of picked) {
      setProgress(done)
      try { await adminApi.moderate('evidence', id, 'approve') } catch (err) { errors[id] = errorMessage(err) }
      done += 1
    }
    setProgress(null)
    setFailed(errors)
    const left = Object.keys(errors).length
    if (left) toast.error(`Đã duyệt ${done - left} nguồn, ${left} nguồn chưa duyệt được. Lý do ghi ở từng nguồn.`)
    else toast.success(`Đã duyệt ${done} nguồn.`)
    load()
  }

  const act = async (type: 'poi' | 'experience' | 'evidence', id: string, action: 'approve' | 'reject' | 'hide') => {
    try {
      await adminApi.moderate(type, id, action)
      toast.success('Đã cập nhật trạng thái.')
      load()
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }
  const actions = (type: 'poi' | 'experience' | 'evidence', id: string, approveOnly = false) => (
    <div className="flex justify-end gap-1">
      {!approveOnly && <IconButton icon={EyeOff} label="Ẩn" disabled={progress !== null} onClick={() => act(type, id, 'hide')} />}
      {!approveOnly && <Button size="sm" variant="secondary" icon={X} disabled={progress !== null} onClick={() => act(type, id, 'reject')}>Từ chối</Button>}
      <Button size="sm" variant="success" icon={Check} disabled={progress !== null} onClick={() => act(type, id, 'approve')}>Duyệt</Button>
    </div>
  )

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <Select aria-label="Trạng thái nội dung" value={status} disabled={progress !== null} onChange={(e) => { setFailed({}); setStatus(e.target.value) }} className="w-auto">
          <option value="pending">Chờ duyệt</option><option value="verified">Đã duyệt</option><option value="rejected">Từ chối</option><option value="hidden">Đã ẩn</option>
        </Select>
        <p className="text-sm text-slate-500">Duyệt trải nghiệm/địa điểm cần có minh chứng hợp lệ còn hiệu lực cho mọi trường bắt buộc. Duyệt một minh chứng thì giá trị đề xuất được ghi ngay vào địa điểm.</p>
      </div>
      {!queue ? <Spinner /> : (
        <>
          <ModerationTable title="Trải nghiệm" count={queue.experiences.length} empty="Không có trải nghiệm nào"
            rows={queue.experiences.map((item) => ({ id: item.id, main: item.title, sub: `Đối tác: ${partners[item.provider_id] ?? '…'}`, status: item.status, actions: status === 'pending' && actions('experience', item.id) }))} />
          <ModerationTable title="Địa điểm" count={queue.pois.length} empty="Không có địa điểm nào"
            rows={queue.pois.map((item) => ({ id: item.id, main: item.name, status: item.status,
              // Places already on the site join the pending list once their sources are complete.
              sub: status === 'pending' && item.status !== 'pending' ? `Đủ nguồn đã duyệt, chờ xác minh. ${item.address}` : item.address,
              actions: status === 'pending' && actions('poi', item.id, item.status !== 'pending') }))} />
          <ModerationTable title="Minh chứng" count={queue.evidence.length} empty="Không có minh chứng nào"
            toolbar={status === 'pending' && queue.evidence.length > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-2">
                <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm text-slate-700">
                  <input type="checkbox" className="h-4 w-4 accent-brand-600" disabled={progress !== null} checked={picked.size === queue.evidence.length}
                    ref={(box) => { if (box) box.indeterminate = picked.size > 0 && picked.size < queue.evidence.length }}
                    onChange={(e) => setPicked(new Set(e.target.checked ? queue.evidence.map((item) => item.id) : []))} />
                  Chọn tất cả {queue.evidence.length} nguồn
                </label>
                <Button size="sm" variant="success" icon={Check} disabled={!picked.size} loading={progress !== null} onClick={() => void approvePicked()}>
                  {progress !== null ? `Đang duyệt ${progress + 1}/${picked.size}` : picked.size ? `Duyệt ${picked.size} nguồn đã chọn` : 'Duyệt nguồn đã chọn'}
                </Button>
              </div>
            )}
            rows={queue.evidence.map((item) => ({
              id: item.id, status: item.status, actions: status === 'pending' && actions('evidence', item.id),
              lead: status === 'pending' && (
                <label className="-my-3 -ml-3 grid h-11 w-11 shrink-0 cursor-pointer place-items-center">
                  <input type="checkbox" className="h-4 w-4 accent-brand-600" disabled={progress !== null} checked={picked.has(item.id)}
                    aria-label={`Chọn nguồn ${item.source_label || item.source_uri} của ${item.target_name ?? 'mục này'}`}
                    onChange={(e) => setPicked((old) => { const next = new Set(old); if (e.target.checked) next.add(item.id); else next.delete(item.id); return next })} />
                </label>
              ),
              main: isSafeHttpsUrl(item.source_uri)
                ? <a href={item.source_uri} target="_blank" rel="noreferrer" title={item.source_uri} className="text-brand-600 hover:underline">{item.source_label || item.source_uri}</a>
                : item.source_label || item.source_uri,
              sub: `${item.target_name ?? item.target_type ?? 'Chưa rõ địa điểm'}, ${item.source_type === 'official_website' ? 'trang chính thức' : 'trang khác'}, ${item.fields_covered.length} trường, xem ngày ${formatDate(item.observed_at)}, hết hạn ${formatDate(item.expires_at)}`,
              detail: (
                <>
                  {item.notes && <p className="mt-1 max-w-2xl break-words text-xs text-slate-600">{item.notes}</p>}
                  {failed[item.id] && <p className="mt-1 text-xs font-medium text-rose-700">Chưa duyệt được: {failed[item.id]}</p>}
                  {Object.keys(item.proposed_values).length > 0 && <ProposedValues proposed={item.proposed_values} current={item.current_values} />}
                </>
              ),
            }))} />
        </>
      )}
    </div>
  )
}

const FACTS: Record<string, string> = {
  name: 'Tên', address: 'Địa chỉ', latitude: 'Vĩ độ', longitude: 'Kinh độ', category: 'Danh mục', ticket_price_vnd: 'Giá vé', opening_hours: 'Giờ mở cửa',
}

function factText(field: string, value: FactValue | undefined): string {
  if (value === null || value === undefined || value === '') return 'Chưa rõ'
  if (field === 'ticket_price_vnd') return value === 0 ? 'Miễn phí' : formatMoney(Number(value))
  return String(value)
}

function ProposedValues({ proposed, current }: { proposed: Record<string, FactValue>; current: Record<string, FactValue> }) {
  return (
    <table className="mt-2 w-full max-w-2xl table-fixed text-left text-xs">
      <thead className="text-slate-500"><tr>{['Thông tin', 'Đang dùng', 'Đề xuất'].map((label) => <th key={label} scope="col" className="py-1 pr-3 font-medium">{label}</th>)}</tr></thead>
      <tbody>
        {Object.keys(FACTS).filter((field) => field in proposed).map((field) => {
          const [now, next] = [factText(field, current[field]), factText(field, proposed[field])]
          return (
            <tr key={field} className="border-t border-slate-100">
              <th scope="row" className="py-1 align-top pr-3 font-normal text-slate-500">{FACTS[field]}</th>
              <td className="break-words py-1 align-top! pr-3 text-slate-600">{now}</td>
              <td className={`break-words py-1 align-top! ${now === next ? 'text-slate-600' : 'font-semibold text-slate-900'}`}>{next}</td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

function ModerationTable({ title, count, empty, toolbar, rows }: { title: string; count: number; empty: string; toolbar?: React.ReactNode; rows: Array<{ id: string; lead?: React.ReactNode; main: React.ReactNode; sub: string; detail?: React.ReactNode; status: string; actions: React.ReactNode }> }) {
  return (
    <Card className="overflow-hidden">
      <CardHeader title={<span className="flex items-center gap-2">{title} <Badge>{count}</Badge></span>} />
      {toolbar}
      {rows.length === 0 ? <p className="px-5 py-6 text-center text-sm text-slate-500">{empty}</p> : (
        <ul className="divide-y divide-slate-100">
          {rows.map((row) => (
            <li key={row.id} className="flex flex-wrap items-center gap-4 px-5 py-3">
              {row.lead}
              <div className={`min-w-0 flex-1 ${row.detail ? 'basis-72' : ''}`}><p className="truncate text-sm font-medium text-slate-900">{row.main}</p><p className="break-words text-xs text-slate-500">{row.sub}</p>{row.detail}</div>
              <StatusBadge status={row.status} />
              {row.actions}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

/* ---------- Banners (sample data) ---------- */

const EMPTY_BANNER: Banner = { id: '', title: '', subtitle: '', image_url: '', link_url: '/', is_active: true, sort_order: 0, starts_at: null, ends_at: null }

function Banners() {
  const toast = useToast()
  const [items, setItems] = useState<Banner[] | null>(null)
  const [editing, setEditing] = useState<Banner | null>(null)
  const load = () => adminApi.banners().then(setItems).catch((err) => { toast.error(errorMessage(err)); setItems([]) })
  useEffect(() => { void load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const save = async (event: FormEvent) => {
    event.preventDefault()
    if (!editing) return
    try {
      await adminApi.saveBanner(editing)
      setEditing(null)
      toast.success('Đã lưu banner.')
      void load()
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  return (
    <>
      <div className="mb-4 flex items-center justify-between"><p className="text-sm text-slate-500">Banner đang bật hiển thị ở đầu trang chủ web theo thứ tự.</p><Button icon={Plus} onClick={() => setEditing({ ...EMPTY_BANNER, sort_order: items?.length ?? 0 })}>Thêm banner</Button></div>
      {!items ? <Spinner /> : items.length === 0 ? <Card><EmptyState icon={ImagePlus} title="Chưa có banner" /></Card> : (
        <div className="grid gap-5 md:grid-cols-2">
          {items.map((banner) => (
            <Card key={banner.id} className="overflow-hidden">
              <div className="h-40 bg-slate-100">{banner.image_url && <img src={banner.image_url} alt="" className="h-full w-full object-cover" />}</div>
              <div className="flex items-start justify-between gap-3 px-4 pt-4">
                <div className="min-w-0"><p className="font-bold">{banner.title}</p><p className="text-sm text-slate-600">{banner.subtitle}</p></div>
                {banner.is_active ? <Badge tone="green" dot>Đang hiển thị</Badge> : <Badge dot>Tắt</Badge>}
              </div>
              <div className="flex items-center justify-between px-4 py-3 text-sm">
                <span className="truncate text-slate-500">Thứ {banner.sort_order + 1}, dẫn tới {banner.link_url}</span>
                <div className="flex gap-1">
                  <IconButton icon={Pencil} label="Sửa" onClick={() => setEditing(banner)} />
                  <IconButton icon={Trash2} label="Xóa" className="text-rose-600" onClick={async () => { await adminApi.deleteBanner(banner.id).catch((err) => toast.error(errorMessage(err))); void load() }} />
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
      <Modal open={!!editing} onClose={() => setEditing(null)} title={editing?.id ? 'Sửa banner' : 'Thêm banner'}
        footer={<><Button variant="secondary" onClick={() => setEditing(null)}>Hủy</Button><Button type="submit" form="banner-form">Lưu</Button></>}>
        {editing && (
          <form id="banner-form" onSubmit={save} className="space-y-4">
            <Field label="Tiêu đề" required><Input value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} required /></Field>
            <Field label="Mô tả ngắn"><Input value={editing.subtitle} onChange={(e) => setEditing({ ...editing, subtitle: e.target.value })} /></Field>
            <Field label="Ảnh (URL)" required><Input value={editing.image_url} onChange={(e) => setEditing({ ...editing, image_url: e.target.value })} required /></Field>
            {editing.image_url && <img src={editing.image_url} alt="" className="h-32 w-full rounded-lg object-cover" />}
            <div className="grid gap-4 sm:grid-cols-[1fr_120px]">
              <Field label="Liên kết khi bấm" hint="Đường dẫn trong web (/explore) hoặc HTTPS"><Input value={editing.link_url} onChange={(e) => setEditing({ ...editing, link_url: e.target.value })} /></Field>
              <Field label="Thứ tự"><Input type="number" min={0} value={editing.sort_order} onChange={(e) => setEditing({ ...editing, sort_order: Number(e.target.value) })} /></Field>
            </div>
            <Toggle checked={editing.is_active} onChange={(v) => setEditing({ ...editing, is_active: v })} label="Hiển thị trên trang chủ" />
          </form>
        )}
      </Modal>
    </>
  )
}

/* ---------- Articles (sample data) ---------- */

const EMPTY_ARTICLE: Article = { id: '', title: '', slug: '', excerpt: '', body: '', cover_url: '', status: 'draft', category: 'Cẩm nang', published_at: null, updated_at: '' }
const slugify = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')

function Articles() {
  const toast = useToast()
  const [items, setItems] = useState<Article[] | null>(null)
  const [editing, setEditing] = useState<Article | null>(null)
  const load = () => adminApi.articles().then(setItems).catch((err) => { toast.error(errorMessage(err)); setItems([]) })
  useEffect(() => { void load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const open = async (article: Article) => {
    try {
      setEditing(await adminApi.article(article.id))  // the list omits the body
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  const save = async (status: Article['status']) => {
    if (!editing) return
    try {
      await adminApi.saveArticle({ ...editing, status })
      setEditing(null)
      toast.success(status === 'published' ? 'Đã đăng bài viết.' : 'Đã lưu nháp.')
      void load()
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  return (
    <>
      <div className="mb-4 flex items-center justify-between"><p className="text-sm text-slate-500">Bài đã đăng hiển thị ở mục Cẩm nang trên web.</p><Button icon={Plus} onClick={() => setEditing({ ...EMPTY_ARTICLE })}>Viết bài</Button></div>
      <Card className="overflow-hidden">
        {!items ? <Spinner /> : items.length === 0 ? <EmptyState icon={FileText} title="Chưa có bài viết" /> : (
          <ul className="divide-y divide-slate-100">
            {items.map((article) => (
              <li key={article.id} className="flex items-center gap-4 px-5 py-3.5">
                <div className="h-14 w-20 shrink-0 overflow-hidden rounded-lg bg-slate-100">{article.cover_url && <img src={article.cover_url} alt="" className="h-full w-full object-cover" />}</div>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium text-slate-900">{article.title}</p>
                  <p className="truncate text-xs text-slate-500">{article.category}, /{article.slug}, cập nhật {formatDateTime(article.updated_at)}</p>
                </div>
                <StatusBadge status={article.status} />
                <IconButton icon={Pencil} label="Sửa" onClick={() => void open(article)} />
                <IconButton icon={Trash2} label="Xóa" className="text-rose-600" onClick={async () => { await adminApi.deleteArticle(article.id).catch((err) => toast.error(errorMessage(err))); void load() }} />
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Modal open={!!editing} onClose={() => setEditing(null)} size="lg" title={editing?.id ? 'Sửa bài viết' : 'Viết bài mới'}
        footer={<><Button variant="secondary" onClick={() => setEditing(null)}>Hủy</Button><Button variant="secondary" onClick={() => save('draft')}>Lưu nháp</Button><Button onClick={() => save('published')} disabled={!editing?.title}>Đăng bài</Button></>}>
        {editing && (
          <div className="space-y-4">
            <Field label="Tiêu đề" required><Input value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} /></Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Đường dẫn" hint={`/${editing.slug || slugify(editing.title) || '…'}`}><Input value={editing.slug} onChange={(e) => setEditing({ ...editing, slug: slugify(e.target.value) })} placeholder="tự tạo từ tiêu đề" /></Field>
              <Field label="Chuyên mục">
                <Select value={editing.category} onChange={(e) => setEditing({ ...editing, category: e.target.value })}>
                  <option>Cẩm nang</option><option>Trải nghiệm</option><option>Sự kiện</option><option>Tin tức</option>
                </Select>
              </Field>
            </div>
            <Field label="Ảnh bìa (URL)"><Input value={editing.cover_url} onChange={(e) => setEditing({ ...editing, cover_url: e.target.value })} /></Field>
            <Field label="Tóm tắt"><Textarea value={editing.excerpt} onChange={(e) => setEditing({ ...editing, excerpt: e.target.value })} className="min-h-[64px]" /></Field>
            <Field label="Nội dung" hint="Hỗ trợ Markdown"><Textarea value={editing.body ?? ''} onChange={(e) => setEditing({ ...editing, body: e.target.value })} className="min-h-[220px] font-mono text-[13px]" /></Field>
          </div>
        )}
      </Modal>
    </>
  )
}

/* ---------- Collections (sample data) ---------- */

function Collections() {
  const toast = useToast()
  const [items, setItems] = useState<Collection[] | null>(null)
  const [places, setPlaces] = useState<AdminPlace[]>([])
  const [editing, setEditing] = useState<Collection | null>(null)
  const load = () => adminApi.collections().then(setItems).catch((err) => { toast.error(errorMessage(err)); setItems([]) })
  useEffect(() => { void load(); adminApi.places().then(setPlaces).catch(() => undefined) }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const name = (id: string) => places.find((p) => p.id === id)?.name ?? id

  const save = async (event: FormEvent) => {
    event.preventDefault()
    if (!editing) return
    try {
      await adminApi.saveCollection(editing)
      setEditing(null)
      toast.success('Đã lưu bộ sưu tập.')
      void load()
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  return (
    <>
      <div className="mb-4 flex items-center justify-between"><p className="text-sm text-slate-500">Chỉ địa điểm đang hiển thị mới xuất hiện trong bộ sưu tập trên web.</p><Button icon={Plus} onClick={() => setEditing({ id: '', title: '', description: '', place_ids: [], is_active: true, sort_order: items?.length ?? 0 })}>Tạo bộ sưu tập</Button></div>
      {!items ? <Spinner /> : items.length === 0 ? <Card><EmptyState icon={Layers} title="Chưa có bộ sưu tập" /></Card> : (
        <div className="grid gap-5 md:grid-cols-2">
          {items.map((collection) => (
            <Card key={collection.id} className="p-5">
              <div className="flex items-start justify-between gap-3">
                <div><p className="font-semibold text-slate-900">{collection.title}</p><p className="mt-0.5 text-sm text-slate-500">{collection.description}</p></div>
                <div className="flex gap-1">
                  <IconButton icon={Pencil} label="Sửa" onClick={() => setEditing(collection)} />
                  <IconButton icon={Trash2} label="Xóa" className="text-rose-600" onClick={async () => { await adminApi.deleteCollection(collection.id).catch((err) => toast.error(errorMessage(err))); void load() }} />
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">{collection.place_ids.map((id) => <Badge key={id} tone="brand">{name(id)}</Badge>)}</div>
            </Card>
          ))}
        </div>
      )}
      <Modal open={!!editing} onClose={() => setEditing(null)} title={editing?.id ? 'Sửa bộ sưu tập' : 'Tạo bộ sưu tập'}
        footer={<><Button variant="secondary" onClick={() => setEditing(null)}>Hủy</Button><Button type="submit" form="collection-form">Lưu</Button></>}>
        {editing && (
          <form id="collection-form" onSubmit={save} className="space-y-4">
            <Field label="Tên bộ sưu tập" required><Input value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} required /></Field>
            <Field label="Mô tả"><Textarea value={editing.description} onChange={(e) => setEditing({ ...editing, description: e.target.value })} className="min-h-[64px]" /></Field>
            <div>
              <p className="mb-2 text-sm font-medium text-slate-700">Địa điểm</p>
              <div className="max-h-56 space-y-1 overflow-y-auto rounded-lg border border-slate-200 p-2">
                {places.map((place) => (
                  <label key={place.id} className="flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm hover:bg-slate-50">
                    <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-brand-600" checked={editing.place_ids.includes(place.id)}
                      onChange={(e) => setEditing({ ...editing, place_ids: e.target.checked ? [...editing.place_ids, place.id] : editing.place_ids.filter((id) => id !== place.id) })} />
                    {place.name} <span className="text-slate-500">{place.district ?? '—'}</span> <StatusBadge status={place.status} />
                  </label>
                ))}
              </div>
            </div>
            <Toggle checked={editing.is_active} onChange={(v) => setEditing({ ...editing, is_active: v })} label="Hiển thị trên trang chủ web" />
          </form>
        )}
      </Modal>
      {places.length === 0 && items && <Alert tone="brand">Thêm địa điểm trước để đưa vào bộ sưu tập.</Alert>}
    </>
  )
}

