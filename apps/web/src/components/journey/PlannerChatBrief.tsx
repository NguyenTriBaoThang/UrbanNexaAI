import { Check, Circle } from 'lucide-react'
import type { Locale } from '../../i18n'
import type { ChatTripContext } from '../../journey'

type Requirement = { id: string; label: string; complete: boolean; anchor: string }

const tagLabels: Record<string, { vi: string; en: string }> = {
  'cafe-chill': { vi: 'Cafe', en: 'Cafe' }, 'an-chay': { vi: 'Ăn chay', en: 'Vegetarian food' },
  'an-dia-phuong': { vi: 'Ẩm thực địa phương', en: 'Local food' }, 'hai-san': { vi: 'Hải sản', en: 'Seafood' },
  'thien-nhien': { vi: 'Thiên nhiên', en: 'Nature' }, 'check-in': { vi: 'Check-in', en: 'Photo stops' },
  'lich-su': { vi: 'Lịch sử', en: 'History' }, 'van-hoa': { vi: 'Văn hoá', en: 'Culture' },
  dem: { vi: 'Đời sống về đêm', en: 'Nightlife' }, 'yen-tinh': { vi: 'Yên tĩnh', en: 'Quiet places' },
  'soi-dong': { vi: 'Sôi động', en: 'Lively places' }, 'gia-dinh': { vi: 'Gia đình', en: 'Family friendly' },
  'lang-man': { vi: 'Lãng mạn', en: 'Romantic' }, 'mua-sam': { vi: 'Mua sắm', en: 'Shopping' },
  'view-dep': { vi: 'View đẹp', en: 'Scenic views' }, 'gia-re': { vi: 'Giá rẻ', en: 'Affordable' },
  'sang-trong': { vi: 'Sang trọng', en: 'Upscale' },
}

const paceLabels: Record<string, { vi: string; en: string }> = {
  'thong-tha': { vi: 'Thư thả', en: 'Relaxed' }, vua: { vi: 'Vừa phải', en: 'Balanced' }, day: { vi: 'Đi nhiều', en: 'Packed' },
}

const arrivalLabels: Record<string, { vi: string; en: string }> = {
  'may-bay': { vi: 'Máy bay', en: 'Plane' }, 'xe-khach': { vi: 'Xe khách', en: 'Coach' },
  tau: { vi: 'Tàu hoả', en: 'Train' }, 'tu-lai': { vi: 'Tự lái', en: 'Self-drive' },
}

export function PlannerChatBrief({ context, locale, date, endDate, durationDays, startTime, endTime, durationLabel,
  groupSize, budget, travelModeLabel, requirements, onReturnChat, onGoTo }: {
  context: ChatTripContext; locale: Locale; date: string; endDate: string; durationDays: number
  startTime: string; endTime: string; durationLabel: string; groupSize: number; budget: number
  travelModeLabel: string; requirements: Requirement[]; onReturnChat: () => void
  onGoTo: (requirement: Requirement) => void
}) {
  const en = locale === 'en'
  const complete = requirements.filter((item) => item.complete).length
  const next = requirements.find((item) => !item.complete)
  const formatDate = (value: string) => value
    ? new Intl.DateTimeFormat(en ? 'en-GB' : 'vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', day: 'numeric', month: 'short', year: 'numeric' })
      .format(new Date(`${value}T12:00:00+07:00`))
    : (en ? 'Choose a date' : 'Chọn ngày đi')
  const label = (tag: string) => tagLabels[tag]?.[locale] ?? tag
  const groups = [
    { title: en ? 'Must include' : 'Bắt buộc', tags: context.requiredTags },
    { title: en ? 'Also interested in' : 'Sở thích thêm', tags: context.preferredTags },
    { title: en ? 'Avoid' : 'Muốn tránh', tags: context.avoidedTags },
  ]
  const pace = paceLabels[context.pace]?.[locale] ?? context.pace
  const arrival = context.arrivalMode ? arrivalLabels[context.arrivalMode]?.[locale] ?? context.arrivalMode : null

  const facts: [string, string, string][] = [
    [en ? 'Travel dates' : 'Ngày đi', formatDate(date),
      date ? `${durationDays} ${en ? 'days' : 'ngày'}, ${en ? 'until' : 'đến'} ${formatDate(endDate)}` : (en ? 'Choose a date below' : 'Chọn ngày ở bên dưới')],
    [en ? 'Hours' : 'Khung giờ', `${startTime} – ${endTime}`, [
      context.arrivalTime && `${en ? 'Arrival' : 'Đến nơi'} ${context.arrivalTime}`,
      context.lastDayEnd && `${en ? 'activities finish' : 'xong hoạt động'} ${context.lastDayEnd}`,
      context.departureTime && `${en ? 'leaving city' : 'rời thành phố'} ${context.departureTime}`,
    ].filter(Boolean).join(', ') || durationLabel],
    [en ? 'Travelers' : 'Số người', `${groupSize} ${en ? (groupSize === 1 ? 'person' : 'people') : 'người'}`, (en ? 'Pace: ' : 'Nhịp đi: ') + pace],
    [en ? 'Group budget' : 'Ngân sách nhóm', `${budget.toLocaleString('vi-VN')} ₫`,
      `${Math.floor(budget / Math.max(groupSize, 1)).toLocaleString('vi-VN')} ₫ / ${en ? 'person' : 'người'}`],
    [en ? 'Travel mode' : 'Phương tiện', travelModeLabel || (en ? 'Choose below' : 'Chọn bên dưới'), [
      arrival && `${en ? 'Arriving by ' : 'Đến bằng '}${arrival}`,
      context.originCity && `${en ? 'from ' : 'từ '}${context.originCity}`,
    ].filter(Boolean).join(', ')],
  ]

  return <section className="chat-brief" aria-labelledby="planner-chat-title">
    <div className="chat-brief-main">
      <h2 id="planner-chat-title">{en ? 'What AI Chat understood' : 'Thông tin AI Chat đã hiểu'}</h2>
      <p>{en ? `Chat trip #${context.tripId}. Check the details and add what is missing.` : `Chuyến Chat #${context.tripId}. Xem lại và bổ sung phần còn thiếu.`}{' '}
        <button type="button" className="link-btn" onClick={onReturnChat}>{en ? 'Edit in chat' : 'Sửa trong Chat'}</button></p>
      <dl>{facts.map(([term, value, note]) => <div key={term}><dt>{term}</dt><dd>{value}{note && <small>{note}</small>}</dd></div>)}
        {groups.filter((group) => group.tags.length > 0).map((group) => <div key={group.title}><dt>{group.title}</dt>
          <dd>{group.tags.map(label).join(', ')}</dd></div>)}</dl>
    </div>
    <aside className="chat-brief-ready">
      <h3>{next ? (en ? `${requirements.length - complete} details left` : `Còn thiếu ${requirements.length - complete} thông tin`) : (en ? 'Ready to find routes' : 'Đủ thông tin để tìm tuyến')}</h3>
      <ul>{requirements.map((item) => <li key={item.id}>
        {item.complete ? <Check size={18} aria-hidden="true" /> : <Circle size={18} aria-hidden="true" />}
        <span>{item.label}</span>
        <button type="button" className="link-btn" onClick={() => onGoTo(item)}>{item.complete ? (en ? 'Change' : 'Đổi') : (en ? 'Add' : 'Bổ sung')}</button>
      </li>)}</ul>
      <p>{en
        ? 'Suggestions use the District 1 pilot catalog. Required and avoided tags are kept, but are not yet applied as hard filters.'
        : 'Gợi ý dùng danh mục thí điểm Quận 1. Mục bắt buộc và mục muốn tránh được giữ lại nhưng chưa lọc cứng.'}</p>
    </aside>
  </section>
}
