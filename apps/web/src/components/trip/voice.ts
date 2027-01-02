import type { DisruptionReq, Proposal } from '../../api/trips'
import type { Plan, Session } from './assistant'
import type { Selected } from './place'
import { multiDayTotal, unchecked } from './stopFacts'

type Intent =
  | { kind: 'stop' | 'cancel' | 'confirm' | 'repeat' | 'budget' | 'guide' | 'next' | 'schedule' | 'nearby' | 'invalid' | 'message' }
  | { kind: 'select'; index: number }
  | { kind: 'disruption'; change: Pick<DisruptionReq, 'kind' | 'minutes'> }

const numbers: Record<string, number> = {
  mot: 1, hai: 2, ba: 3, bon: 4, nam: 5, one: 1, two: 2, three: 3, four: 4, five: 5,
}
const delays: Record<string, number> = {
  nam: 5, muoi: 10, 'muoi lam': 15, 'hai muoi': 20, 'ba muoi': 30, 'bon muoi lam': 45, 'sau muoi': 60,
  five: 5, ten: 10, fifteen: 15, twenty: 20, thirty: 30, 'forty five': 45, sixty: 60,
}

/** Only whole commands match. In particular, never treat a sentence containing "confirm" as approval. */
export function voiceIntent(text: string): Intent {
  const cmd = text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd')
    .replace(/['’]/g, '').replace(/[.,!?;:…]/g, ' ').replace(/\s+/g, ' ').trim()
  // Allow observed short-command mishearings only for stopping the microphone.
  if (/^(dung (lai|nghe|tro chuyen)|sung tro chuyen|tu nghe|tat (mic|micro|dong hanh|giong noi)|stop( listening)?|end conversation)$/.test(cmd)) return { kind: 'stop' }
  if (/^(huy( bo)?|bo qua|khong|cancel|no)$/.test(cmd)) return { kind: 'cancel' }
  if (/^(xac nhan|toi dong y|i confirm|confirm)$/.test(cmd)) return { kind: 'confirm' }
  if (/^(doc lai|nhac lai|repeat|say that again)$/.test(cmd)) return { kind: 'repeat' }
  if (/^(ngan sach|con (lai )?bao nhieu tien|budget|how much (money )?is left|remaining budget)$/.test(cmd)) return { kind: 'budget' }
  if (/^(thuyet minh( diem nay)?|gioi thieu diem nay|tell me about this (stop|place)|audio guide)$/.test(cmd)) return { kind: 'guide' }
  if (/^(diem (den )?(tiep theo|ke tiep)( la gi)?|next stop|whats next)$/.test(cmd)) return { kind: 'next' }
  if (/^(diem (nao )?gan (toi|nhat)|gan day|nearest stop|whats nearby)$/.test(cmd)) return { kind: 'nearby' }
  if (/^((doc |xem )?lich trinh( hom nay)?|(read )?(my )?(schedule|itinerary))$/.test(cmd)) return { kind: 'schedule' }
  const pick = cmd.match(/^(?:chon (?:phuong an|lich)(?: so| thu)?|(?:choose |select )?option(?: number)?) (\w+)$/)
  if (pick) {
    const number = numbers[pick[1]] ?? Number(pick[1])
    return Number.isInteger(number) && number > 0 ? { kind: 'select', index: number - 1 } : { kind: 'invalid' }
  }
  if (/^(chon phuong an|choose option|select option|xac nhan |confirm )/.test(cmd)) return { kind: 'invalid' }
  if (/^((troi |dang |troi dang )?mua( roi)?|doi lich tranh mua|its raining|rain|rain plan)$/.test(cmd)) return { kind: 'disruption', change: { kind: 'rain' } }
  if (/^((cho nay |diem nay |dia diem nay )?dong cua( roi)?|(this (place|stop) is |its )?closed)$/.test(cmd)) return { kind: 'disruption', change: { kind: 'closed' } }
  if (/^(doi (cho|diem) nay|swap this (place|stop))$/.test(cmd)) return { kind: 'disruption', change: { kind: 'disliked' } }
  const late = cmd.match(/^(?:(?:toi |tui |minh )?(?:se )?(?:den )?(?:tre|muon) ([a-z\d ]+) phut|(?:im |i am )?(?:running )?([a-z\d ]+) minutes? late)$/)
  if (late) {
    const raw = late[1] ?? late[2]
    const minutes = /^\d+$/.test(raw) ? Number(raw) : delays[raw]
    return minutes >= 5 && minutes <= 240 ? { kind: 'disruption', change: { kind: 'late', minutes } } : { kind: 'invalid' }
  }
  return { kind: 'message' }
}

export function speechText(text: string) {
  const clean = text.replace(/https?:\/\/\S+/g, '').replace(/[\[\]<>\x00-\x1f*_#]+/g, ' ').replace(/\s+/g, ' ').trim()
  if (clean.length <= 420) return clean
  return clean.slice(0, 416).replace(/\s+\S*$/, '') + '…'
}

type Costs = Pick<Plan, 'itinerary' | 'places'>
export function budgetVoice(plan: Costs, en: boolean, budget?: number | null) {
  const { itinerary, places } = plan
  const { vnd, unknown } = multiDayTotal(itinerary, places)
  if (unknown || unchecked(itinerary, places) || !Number.isFinite(vnd) || itinerary.days.some(d => d.stops.some(s => !places[s.place_id]))) {
    return en ? 'Some prices are missing or unverified.' : 'Một số khoản chưa có giá hoặc chưa được kiểm chứng.'
  }
  const money = (n: number) => Math.abs(n).toLocaleString(en ? 'en-US' : 'vi-VN') + (en ? ' VND' : ' đồng')
  const total = en ? 'Estimated total ' + money(vnd) : 'Tổng dự kiến ' + money(vnd)
  if (budget == null) return total
  return total + (budget < vnd ? (en ? ', over budget by ' : ', vượt ngân sách ') : (en ? ', estimated remainder ' : ', dự kiến còn ')) + money(budget - vnd)
}

export function choiceVoice(options: Array<Costs & { title: string }>, en: boolean) {
  const choices = options.map((o, i) => (i + 1) + '. ' + o.title + '. ' + budgetVoice(o, en)).join('. ')
  return (en ? 'Say choose option one, or another number. ' : 'Hãy nói chọn phương án một, hoặc số khác. ') + choices
}

export function proposalVoice(proposal: Proposal, en: boolean) {
  return proposal.options?.length ? choiceVoice(proposal.options, en)
    : (en ? 'No feasible alternative. Your itinerary is unchanged.' : 'Chưa có phương án phù hợp. Lịch trình vẫn giữ nguyên.')
}

export function replyVoice(session: Session, en: boolean): string {
  const last = session.turns[session.turns.length - 1]
  if (last?.stopped) return ''
  if (last?.failure) return en ? last.failure.en : last.failure.vi
  if (session.pending) return session.pending.text
  if (last?.questions?.length) return last.questions.map(q => q.text).join(' ')
  if (last?.offered && session.view === 'options') return choiceVoice(session.options, en)
  if (last?.offered && session.plan) return session.plan.itinerary.summary || budgetVoice(session.plan, en, session.plan.brief?.budget_vnd)
  if (last?.places?.length) return [last.text, ...last.places.slice(0, 3).map(p => p.name)].join('. ')
  return last?.text || session.plan?.itinerary.summary || ''
}

export function itineraryStops(plan: Plan) {
  return plan.itinerary.days.flatMap((d, day) => d.stops.map((s, stop) => ({
    day, stop, date: d.date, time: s.start_time, place: plan.places[s.place_id],
  })))
}

export function voiceStop(plan: Plan, selected: Selected, next: boolean, now = new Date()) {
  const stops = itineraryStops(plan)
  if (selected && selected !== 'stay') {
    const index = stops.findIndex(s => s.day === selected.day && s.stop === selected.stop)
    return index === -1 ? undefined : stops[index + Number(next)]
  }
  // Trip dates and times are local to Vietnam, independent of the visitor's device timezone.
  const local = new Date(now.getTime() + 7 * 3600000).toISOString()
  if (!next) {
    const current = stops.find(s => {
      if (s.date !== local.slice(0, 10)) return false
      const start = Date.parse(s.date + 'T' + s.time + '+07:00')
      const elapsed = (now.getTime() - start) / 60000
      return elapsed >= 0 && elapsed < plan.itinerary.days[s.day].stops[s.stop].duration_min
    })
    if (current) return current
  }
  return stops.find(s => !s.date || s.date + 'T' + s.time >= local.slice(0, 16))
}

export function stopLabel(s: ReturnType<typeof itineraryStops>[number], en: boolean) {
  return (en ? 'Day ' : 'Ngày ') + (s.day + 1) + ', ' + s.time + ', ' + s.place.name
}

export function nearestVoice(plan: Plan, position: GeolocationPosition, en: boolean) {
  const { latitude, longitude, accuracy } = position.coords
  if (!Number.isFinite(accuracy) || accuracy > 150) return en ? 'Location is too imprecise.' : 'Vị trí chưa đủ chính xác.'
  const rad = Math.PI / 180
  const stops = itineraryStops(plan).filter(s => s.place && Number.isFinite(s.place.lat) && Number.isFinite(s.place.lon))
  const closest = stops.map(s => {
    const a = Math.sin((s.place.lat - latitude) * rad / 2) ** 2 + Math.cos(latitude * rad) * Math.cos(s.place.lat * rad)
      * Math.sin((s.place.lon - longitude) * rad / 2) ** 2
    return { s, meters: Math.round(12742000 * Math.asin(Math.min(1, Math.sqrt(a)))) }
  }).sort((a, b) => a.meters - b.meters)[0]
  if (!closest) return en ? 'No coordinates available.' : 'Chưa có tọa độ điểm dừng.'
  const label = stopLabel(closest.s, en)
  return en ? label + ', about ' + closest.meters + ' meters away in a straight line.'
    : label + ', cách khoảng ' + closest.meters + ' mét theo đường thẳng.'
}
