import { useEffect, useMemo, useState } from 'react'
import { CalendarPlus, MessageSquareText, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Change, Composer, Proposal, Working } from '../../components/agent'
import { Alert, Button, Card, CardHeader, EmptyState, Field, Input, PageHeader, Spinner, StatusBadge, useToast } from '../../components/ui'
import { errorMessage, partnerApi } from '../../lib/api'
import { localInputToIso } from '../../lib/format'
import type { Experience } from '../../lib/types'
import { slotAssistantApi, type SlotAssistantPreview } from '../../lib/partnerTools'

const TZ = 'Asia/Ho_Chi_Minh'
const dayFmt = new Intl.DateTimeFormat('sv-SE', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' })
const longDay = new Intl.DateTimeFormat('vi-VN', { timeZone: TZ, weekday: 'long', day: 'numeric', month: 'numeric' })
const timeFmt = new Intl.DateTimeFormat('vi-VN', { timeZone: TZ, hour: '2-digit', minute: '2-digit' })

const ACTION: Record<string, string> = { CANCEL_SLOT: 'Hủy ca', UPDATE_CAPACITY: 'Cập nhật số chỗ', PAUSE_DAY: 'Nghỉ cả ngày hôm nay' }
const EXAMPLES = ['Hủy ca này giúp tôi, máy hỏng.', 'Ca này còn 4 chỗ thôi.', 'Hôm nay cơ sở nghỉ, dừng nhận khách.']
const seats = (count: number | null) => (count === null ? 'chưa rõ số chỗ' : `còn ${count} chỗ`)

type SlotChoice = {
  id: string
  start_at: string
  end_at: string
  available_reported: number | null
  status: string
  experience_title: string
  local_date: string
}

export function PartnerSlotAssistantPage() {
  const toast = useToast()
  const [providerId, setProviderId] = useState('')
  const [experiences, setExperiences] = useState<Experience[] | null>(null)
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const [message, setMessage] = useState('')
  const [preview, setPreview] = useState<SlotAssistantPreview | null>(null)
  const [expiresAt, setExpiresAt] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [loading, setLoading] = useState(false)

  const load = () => Promise.all([partnerApi.profile(), partnerApi.experiences()])
    .then(([profile, list]) => { setProviderId(profile.id); setExperiences(list) })
    .catch((err) => { toast.error(errorMessage(err)); setExperiences((current) => current ?? []) })
  useEffect(() => { void load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const slots: SlotChoice[] = useMemo(() => (experiences ?? []).flatMap((experience) => experience.slots
    .filter((slot) => slot.status !== 'cancelled')
    .map((slot) => ({
      id: slot.id, start_at: slot.start_at, end_at: slot.end_at, available_reported: slot.available_reported,
      status: slot.status, experience_title: experience.title, local_date: dayFmt.format(new Date(slot.start_at)),
    }))), [experiences])

  const selected = slots.filter((slot) => selectedIds.includes(slot.id))
  const selectedDay = selected[0]?.local_date
  const todayHcm = dayFmt.format(new Date())
  const todaySlots = slots.filter((slot) => slot.local_date === todayHcm)
  const needsExpiry = preview?.action_preview.action === 'UPDATE_CAPACITY' && preview.action_preview.new_status === 'open'

  function toggleSlot(slot: SlotChoice, checked: boolean) {
    setError('')
    setNotice('')
    setPreview(null)
    if (checked && selectedDay && selectedDay !== slot.local_date) {
      setError('Mỗi lần chỉ cập nhật được các ca trong cùng một ngày. Hãy bỏ chọn ca của ngày khác trước.')
      return
    }
    setSelectedIds((current) => (checked ? [...new Set([...current, slot.id])] : current.filter((id) => id !== slot.id)))
  }

  async function createPreview() {
    setExpiresAt('')
    setError('')
    setNotice('')
    setPreview(null)
    setLoading(true)
    try {
      setPreview(await slotAssistantApi.preview(providerId, message.trim(), selectedIds))
    } catch (reason) { setError(errorMessage(reason)) }
    finally { setLoading(false) }
  }

  async function confirm() {
    if (!preview) return
    if (needsExpiry && !expiresAt) { setError('Hãy nhập thời điểm số chỗ này hết đúng.'); return }
    setError('')
    setNotice('')
    setLoading(true)
    try {
      const result = await slotAssistantApi.confirm(providerId, preview.confirmation_token, needsExpiry ? localInputToIso(expiresAt) : undefined)
      setNotice(`Đã xong: ${ACTION[result.action] ?? result.action}, ${result.updated_slot_ids.length} ca.`)
      setPreview(null)
      setExpiresAt('')
      setMessage('')
      setSelectedIds([])
      void load()
    } catch (reason) {
      setError(errorMessage(reason))
      const status = (reason as { response?: { status?: number } })?.response?.status
      if (status === 409 || status === 401) { setPreview(null); setExpiresAt(''); void load() }   // the token or the slot version is no longer valid
    }
    finally { setLoading(false) }
  }

  const days = [...new Set(slots.map((slot) => slot.local_date))].sort()
  const plan = preview?.action_preview

  return (
    <>
      <PageHeader title="Trợ lý cập nhật ca" description="Chọn ca, nhắn như đang nói với nhân viên. Trợ lý soạn thay đổi, chỉ lưu khi bạn duyệt." />
      {!experiences ? <Spinner /> : slots.length === 0 ? (
        <Card><EmptyState icon={CalendarPlus} title="Chưa có ca để cập nhật" description="Tạo ca cho trải nghiệm trước, rồi quay lại đây để cập nhật bằng tin nhắn."
          action={<Link to="/partner/experiences"><Button>Mở trải nghiệm</Button></Link>} /></Card>
      ) : (
        <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
          <Card>
            <CardHeader title="Ca cần cập nhật" description={selectedDay ? `Đã chọn ${selected.length} ca, ${longDay.format(new Date(selected[0].start_at))}` : 'Chọn các ca trong cùng một ngày'}
              actions={selected.length > 0
                ? <Button size="sm" variant="ghost" onClick={() => { setSelectedIds([]); setPreview(null) }}>Bỏ chọn</Button>
                : todaySlots.length > 0 && <Button size="sm" variant="secondary" onClick={() => { setSelectedIds(todaySlots.map((slot) => slot.id)); setPreview(null); setError('') }}>Chọn {todaySlots.length} ca hôm nay</Button>} />
            <div className="max-h-[60vh] space-y-4 overflow-y-auto px-3 pb-4">
              {days.map((day) => {
                const list = slots.filter((slot) => slot.local_date === day)
                return (
                  <fieldset key={day}>
                    <legend className="px-2 pb-1.5 text-sm font-semibold text-slate-600 first-letter:uppercase">{day === todayHcm ? 'Hôm nay' : longDay.format(new Date(list[0].start_at))}</legend>
                    <div className="grid gap-1.5">
                      {list.map((slot) => (
                        <label key={slot.id} className="slot-pick">
                          <input type="checkbox" checked={selectedIds.includes(slot.id)} disabled={loading} onChange={(e) => toggleSlot(slot, e.target.checked)} />
                          <b>{timeFmt.format(new Date(slot.start_at))}</b>
                          <span className="min-w-0 flex-1">{slot.experience_title}<small>đến {timeFmt.format(new Date(slot.end_at))}, {seats(slot.available_reported)}</small></span>
                          <StatusBadge status={slot.status} />
                        </label>
                      ))}
                    </div>
                  </fieldset>
                )
              })}
            </div>
          </Card>

          <div className="space-y-4 xl:sticky xl:top-20">
            <Composer label="Nhắn cho trợ lý" value={message} onChange={(value) => { setMessage(value); setPreview(null) }} onSubmit={() => void createPreview()}
              busy={loading && !preview} disabled={!providerId || !selectedIds.length} minLength={2} submit="Soạn thay đổi" placeholder="Ví dụ: Ca 14 giờ hủy giúp tôi, khách báo bận">
              {selectedIds.length === 0 && 'Chọn ít nhất một ca trước khi gửi.'}
            </Composer>
            {!message && <div className="flex flex-wrap gap-2">{EXAMPLES.map((text) => <button key={text} type="button" className="pick" onClick={() => setMessage(text)}><MessageSquareText />{text}</button>)}</div>}
            {notice && <Alert tone="green">{notice}</Alert>}
            {error && <Alert tone="red">{error}</Alert>}
            {loading && !preview && <Working>Đang đọc tin nhắn và soạn thay đổi</Working>}
            {preview && plan && (
              <Proposal title={ACTION[plan.action] ?? plan.action} description={`${preview.target_slots.length} ca, ${plan.target_time_window}`}
                actions={<>
                  <Button icon={ShieldCheck} loading={loading} onClick={() => void confirm()}>Tôi xác nhận thay đổi này</Button>
                  <Button variant="ghost" disabled={loading} onClick={() => { setPreview(null); setExpiresAt('') }}>Bỏ</Button>
                  <span className="text-sm text-slate-500">Đề xuất có hiệu lực {Math.floor(preview.token_expires_in_seconds / 60)} phút.</span>
                </>}>
                <ul className="grid gap-2">
                  {preview.target_slots.map((slot) => (
                    <li key={slot.slot_id} className="rounded-lg bg-slate-50 p-3.5 text-sm">
                      <p className="font-semibold">{timeFmt.format(new Date(slot.start_at))}, {slot.experience_title}</p>
                      {plan.new_status !== slot.current_status && <p className="mt-2"><Change from={<StatusBadge status={slot.current_status} />} to={<StatusBadge status={plan.new_status} />} /></p>}
                      {plan.available_reported !== null && plan.available_reported !== slot.current_available_reported &&
                        <p className="mt-1.5"><Change from={seats(slot.current_available_reported)} to={<b>{seats(plan.available_reported)}</b>} /></p>}
                    </li>
                  ))}
                </ul>
                {plan.reason_note && <p className="text-sm"><b>Lý do:</b> {plan.reason_note}</p>}
                {plan.confirmation_sms_for_artisan_vi && <div><p className="mb-1.5 text-sm font-semibold">Nội dung xác nhận</p><p className="said">{plan.confirmation_sms_for_artisan_vi}</p></div>}
                {needsExpiry && (
                  <Field label="Số chỗ này đúng đến khi nào?" required hint="Phải trước giờ bắt đầu ca và còn ở phía trước.">
                    <Input type="datetime-local" required value={expiresAt} onChange={(e) => setExpiresAt(e.target.value)} />
                  </Field>
                )}
              </Proposal>
            )}
          </div>
        </div>
      )}
    </>
  )
}
