import { useCallback, useEffect, useRef, useState } from 'react'
import { Check, MessageSquareText, RefreshCw, X } from 'lucide-react'
import { Alert, Button, Card, DescriptionList, Drawer, EmptyState, PageHeader, Spinner, StatusBadge, Tabs } from '../../components/ui'
import { errorMessage } from '../../lib/api'
import { adminAiApi, type AssistantEvent, type AssistantRun, type AssistantRunStatus } from '../../lib/adminAi'
import { formatDateTime } from '../../lib/format'

const LIMIT = 30
const STATUS: Record<AssistantRunStatus, string> = { done: 'Xong', failed: 'Lỗi', stopped: 'Dừng giữa chừng', running: 'Đang chạy' }
const seconds = (ms: number) => ms < 100 ? 'dưới 0,1 giây' : `${(ms / 1000).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} giây`

/** Each step arrives twice, when it starts and when it ends. The end holds everything. */
function lastOfEach(events: AssistantEvent[]): AssistantEvent[] {
  return events.filter((event, i) => event.type !== 'step' || !events.some((later, j) => j > i && later.type === 'step' && later.id === event.id))
}

function Days({ days }: { days: string[][] }) {
  return <>{days.map((stops, day) => <p key={day}>{days.length > 1 && <b>Ngày {day + 1}: </b>}{stops.join(', ')}</p>)}</>
}

function EventBody({ event }: { event: AssistantEvent }) {
  switch (event.type) {
    case 'step':
      return <>
        <p className="flex items-center gap-1.5 font-semibold text-slate-900">
          {event.status === 'done' && <Check className="h-4 w-4" aria-label="Xong" />}{event.status === 'failed' && <X className="h-4 w-4" aria-label="Lỗi" />}{event.label.vi}
        </p>
        {event.detail && <p>{event.detail.vi}</p>}
        {event.ms != null && <p className="text-slate-500">Mất {seconds(event.ms)}</p>}
        {event.status === 'running' && <p className="text-slate-500">Chưa xong thì lượt này kết thúc</p>}
      </>
    case 'understood':
      return <>
        <p className="font-semibold text-slate-900">Hiểu yêu cầu</p>
        <p>{event.facts.map((fact) => `${fact.vi}${fact.said ? '' : ' (đoán)'}`).join(', ')}</p>
      </>
    case 'options':
      return <>
        <p className="font-semibold text-slate-900">Đưa ra {event.options.length} lịch</p>
        {event.options.map((option) => {
          const unmet = option.checks.filter((check) => !check.ok).map((check) => check.vi.toLowerCase())
          return <div key={option.title} className="mt-2">
            <p className="text-slate-900">{option.title}</p>
            <Days days={option.stops} />
            <p className="text-slate-500">Khớp {option.checks.length - unmet.length}/{option.checks.length}{unmet.length > 0 && `, chưa khớp: ${unmet.join(', ')}`}</p>
            {option.missing.length > 0 && <p className="text-slate-500">Kho chưa có: {option.missing.join(', ')}</p>}
          </div>
        })}
      </>
    case 'itinerary':
      return <><p className="font-semibold text-slate-900">Lịch sau khi đổi{event.version != null && `, bản ${event.version}`}</p><Days days={event.stops} /></>
    case 'places':
      return <><p className="font-semibold text-slate-900">Gợi ý địa điểm</p><p>{event.places.join(', ')}</p></>
    case 'error':
      return <><p className="font-semibold text-slate-900">Báo lỗi cho khách</p><p>{event.vi}</p><p className="text-slate-500">Mã {event.code}</p></>
    case 'answer':
    case 'confirm_replan':
      return <><p className="font-semibold text-slate-900">{event.type === 'answer' ? 'Trả lời' : 'Hỏi lại trước khi lập lại cả lịch'}</p><p>{event.text}</p></>
    case 'ask':
      return <><p className="font-semibold text-slate-900">Hỏi thêm khách</p><p>{event.questions.length} câu, xem ở dữ liệu gốc</p></>
    default:
      return <p className="font-semibold text-slate-900">{(event as { type: string }).type}</p>
  }
}

export function AdminAssistantRunsPage() {
  const [status, setStatus] = useState<AssistantRunStatus | ''>('')
  const [runs, setRuns] = useState<AssistantRun[] | null>(null)
  const [more, setMore] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [open, setOpen] = useState<AssistantRun | null>(null)
  const [steps, setSteps] = useState<AssistantEvent[] | null>(null)
  const [stepsError, setStepsError] = useState('')
  const latest = useRef(0)
  const shown = useRef('')

  const load = useCallback(async (before?: string) => {
    const request = ++latest.current
    setLoading(true)
    setError('')
    try {
      const page = await adminAiApi.assistantRuns({ status: status || undefined, before, limit: LIMIT })
      if (request !== latest.current) return   // an older request's answer
      setRuns((current) => (before ? [...(current ?? []), ...page] : page))
      setMore(page.length === LIMIT)
    } catch (reason) {
      if (request === latest.current) setError(errorMessage(reason))
    } finally {
      if (request === latest.current) setLoading(false)
    }
  }, [status])
  useEffect(() => { setRuns(null); void load() }, [load])

  const show = async (run: AssistantRun) => {
    shown.current = run.id
    setOpen(run)
    setSteps(null)
    setStepsError('')
    try {
      const detail = await adminAiApi.assistantRun(run.id)
      if (shown.current === run.id) setSteps(detail.steps)
    } catch (reason) {
      if (shown.current === run.id) setStepsError(errorMessage(reason))
    }
  }

  return (
    <>
      <PageHeader title="Lượt trò chuyện với trợ lý" description="Xem lại trợ lý đã hiểu gì, làm từng bước nào và mất bao lâu. Không hiện tên hay địa chỉ của khách."
        actions={<Button variant="secondary" icon={RefreshCw} loading={loading} onClick={() => void load()}>Tải lại</Button>} />

      <div className="mb-5">
        <Tabs value={status} onChange={setStatus} items={[{ value: '', label: 'Tất cả' }, { value: 'failed', label: STATUS.failed }, { value: 'stopped', label: STATUS.stopped }, { value: 'done', label: STATUS.done }]} />
      </div>

      {error && <div className="mb-4"><Alert tone="red" title="Không tải được danh sách" action={<Button size="sm" variant="secondary" onClick={() => void load()}>Thử lại</Button>}>{error}</Alert></div>}

      <Card className="overflow-hidden">
        {!runs ? (error ? null : <Spinner />) : runs.length === 0 ? (
          <EmptyState icon={MessageSquareText} title="Chưa có lượt nào" description={status ? 'Thử xem tất cả trạng thái.' : 'Khi khách nhắn cho trợ lý, lượt đó sẽ hiện ở đây.'} />
        ) : (
          <>
            <ul className="divide-y divide-slate-100">
              {runs.map((run) => (
                <li key={run.id}>
                  <button type="button" onClick={() => void show(run)} className="grid w-full gap-1 px-5 py-3 text-left hover:bg-slate-50 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:gap-4">
                    <span className="min-w-0">
                      <span className="line-clamp-2 break-words text-sm font-medium text-slate-900">{run.message || 'Khách bấm nút, không gõ chữ'}</span>
                      <span className="text-xs text-slate-500">{formatDateTime(run.created_at)}, {run.guest ? 'chưa đăng nhập' : 'đã đăng nhập'}{run.duration_ms > 0 && `, ${seconds(run.duration_ms)}`}</span>
                    </span>
                    <span><StatusBadge status={run.status === 'done' ? 'ok' : run.status === 'stopped' ? 'timeout' : run.status} label={STATUS[run.status]} /></span>
                  </button>
                </li>
              ))}
            </ul>
            {more && <div className="border-t border-slate-100 p-4 text-center"><Button variant="secondary" loading={loading} onClick={() => void load(runs[runs.length - 1].id)}>Xem lượt cũ hơn</Button></div>}
          </>
        )}
      </Card>

      <Drawer open={open !== null} onClose={() => { shown.current = ''; setOpen(null) }} title="Chi tiết lượt trò chuyện" subtitle={open ? formatDateTime(open.created_at) : undefined}>
        {open && <div className="space-y-6 text-sm text-slate-700">
          <p className="whitespace-pre-line break-words text-base text-slate-900">{open.message || 'Khách bấm nút, không gõ chữ'}</p>
          <DescriptionList items={[
            ['Kết quả', STATUS[open.status]],
            ['Loại', open.kind === 'plan' ? 'Lên lịch mới' : 'Hỏi hoặc sửa nhỏ'],
            ['Tổng thời gian', open.duration_ms > 0 ? seconds(open.duration_ms) : 'Chưa ghi được'],
            ['Model', open.model || 'Chưa gọi tới AI'],
            ['Token', open.model ? `${open.tokens_in.toLocaleString('vi-VN')} vào, ${open.tokens_out.toLocaleString('vi-VN')} ra` : 'Chưa dùng'],
            ['Chuyến đi', open.trip_id != null ? `Số ${open.trip_id}` : 'Chưa lưu'],
          ]} />
          {stepsError ? <Alert tone="red" title="Không tải được các bước" action={<Button size="sm" variant="secondary" onClick={() => void show(open)}>Thử lại</Button>}>{stepsError}</Alert>
            : !steps ? <Spinner /> : <>
              {steps.length === 0 && <p>Lượt này chưa ghi được bước nào.</p>}
              <ol className="space-y-4">
                {lastOfEach(steps).map((event, i) => (
                  <li key={i} className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-3">
                    <span className="tabular-nums text-slate-500">{event.at_ms < 100 ? 'Bắt đầu' : seconds(event.at_ms)}</span>
                    <div className="min-w-0 break-words">
                      <EventBody event={event} />
                    </div>
                  </li>
                ))}
              </ol>
              {steps.length > 0 && <details>
                <summary className="cursor-pointer py-2 font-semibold text-brand-600">Dữ liệu gốc</summary>
                <pre className="overflow-x-auto whitespace-pre-wrap break-words text-xs">{JSON.stringify(steps, null, 2)}</pre>
              </details>}
            </>}
        </div>}
      </Drawer>
    </>
  )
}
