import type { DisruptionReq, Proposal } from '../../api/trips'
import { viewingOld, type Option, type Session } from './assistant'
import type { Selected } from './place'
import { budgetVoice, itineraryStops, nearestVoice, proposalVoice, replyVoice, stopLabel, voiceIntent, voiceStop } from './voice'

export type VoiceReply = { text: string; approve?: () => Promise<VoiceReply> }

type Context = {
  en: boolean
  session: Session
  selected: Selected
  proposal: Proposal | null
  current: () => Session
  send: (text: string) => Promise<void> | undefined
  confirm: (yes: boolean) => Promise<void> | undefined
  choose: (option: Option) => void | Promise<void>
  disrupt: (change: DisruptionReq) => Promise<Proposal | undefined>
  apply: (index: number) => Promise<boolean | undefined>
  dismiss: () => void
}

export async function voiceTurn(text: string, ctx: Context): Promise<VoiceReply> {
  const { session, selected, proposal, en } = ctx
  const { plan, pending } = session
  const intent = voiceIntent(text)
  const unavailable = { text: en ? 'Select an itinerary first.' : 'Bạn chọn một lịch trình trước nhé.' }
  const failure = { text: en ? 'Could not update the trip. Check the itinerary.' : 'Chưa thể cập nhật. Bạn kiểm tra lại lịch trình nhé.' }
  const ask = (question: string, approve: () => Promise<VoiceReply>): VoiceReply => ({
    text: (en ? 'Say I confirm or cancel. ' : 'Nói tôi đồng ý hoặc hủy. ') + question,
    approve: async () => ctx.current() === session ? approve() : failure,
  })
  const answer = (): VoiceReply => {
    const after = ctx.current()
    if (!after.pending) return { text: replyVoice(after, en) }
    return voiceTurnForPending(after)
  }
  function voiceTurnForPending(after: Session): VoiceReply {
    return {
      text: (en ? 'Say I confirm or cancel. ' : 'Nói tôi đồng ý hoặc hủy. ') + after.pending!.text,
      approve: async () => {
        if (ctx.current() !== after) return failure
        await ctx.confirm(true)
        return answer()
      },
    }
  }
  if (intent.kind === 'cancel') {
    if (pending) ctx.confirm(false)
    else if (proposal) ctx.dismiss()
    return { text: en ? 'Cancelled.' : 'Đã hủy.' }
  }
  if (intent.kind === 'confirm') return { text: en ? 'There is no active voice confirmation.' : 'Chưa có yêu cầu thoại chờ xác nhận.' }
  if (intent.kind === 'repeat') return proposal ? { text: proposalVoice(proposal, en) } : answer()
  if (intent.kind === 'invalid') return { text: en ? 'Check the option number or a delay of 5 to 240 minutes.' : 'Bạn kiểm tra số phương án hoặc thời gian trễ từ 5 đến 240 phút nhé.' }
  if (intent.kind === 'budget') return plan ? { text: budgetVoice(plan, en, plan.brief?.budget_vnd) } : unavailable
  if (intent.kind === 'nearby') {
    if (!plan) return unavailable
    try {
      const pos = await new Promise<GeolocationPosition>((resolve, reject) =>
        navigator.geolocation.getCurrentPosition(resolve, reject, { timeout: 8000, maximumAge: 20000, enableHighAccuracy: true }))
      return { text: nearestVoice(plan, pos, en) }
    } catch { return { text: en ? 'Location unavailable. Check location access.' : 'Chưa lấy được vị trí. Bạn kiểm tra quyền định vị nhé.' } }
  }
  if (['guide', 'next', 'schedule', 'disruption'].includes(intent.kind)) {
    if (!plan || session.view !== 'plan') return unavailable
    const stop = voiceStop(plan, selected, intent.kind === 'next')
    if (!stop?.place) return { text: en ? 'Select a stop on the itinerary.' : 'Bạn chọn một điểm trong lịch trình nhé.' }
    const label = stopLabel(stop, en)
    if (intent.kind === 'schedule') return { text: itineraryStops(plan).filter(s => s.day === stop.day && s.place).map(s => stopLabel(s, en)).join('. ') }
    if (intent.kind === 'guide') return { text: label + '. ' + (stop.place.details?.about || stop.place.description || (en ? 'No description available.' : 'Chưa có lời giới thiệu.')) }
    if (intent.kind === 'next') return { text: label }
    if (intent.kind === 'disruption') {
      if (!plan.saved || !session.trip || viewingOld(session)) {
        return { text: en ? 'Open the latest saved itinerary for alternatives.' : 'Hãy mở bản đã lưu mới nhất để nhận phương án thay thế.' }
      }
      const change = intent.change
      const result = await ctx.disrupt({ ...change, day_index: stop.day, ...(change.kind === 'rain' ? {} : { stop_index: stop.stop }) })
      const target = change.kind === 'rain' ? (en ? 'Rain on day ' : 'Tránh mưa ngày ') + (stop.day + 1) : label
      return result ? { text: target + '. ' + proposalVoice(result, en) } : failure
    }
  }
  if (viewingOld(session)) return { text: en ? 'Open the latest version before editing.' : 'Hãy mở bản mới nhất trước khi sửa.' }
  if (intent.kind === 'select') {
    const i = intent.index
    const option = proposal ? proposal.options?.[i] : session.view === 'options' ? session.options[i] : undefined
    if (!option) return { text: en ? 'That option is unavailable.' : 'Chưa có phương án này.' }
    const info = (en ? 'Option ' : 'Phương án ') + (i + 1) + '. ' + option.title + '. ' + budgetVoice(option, en, plan?.brief?.budget_vnd)
    return ask(info + ('explanation' in option ? '. ' + option.explanation : ''), async () => {
      if (proposal) {
        if (!await ctx.apply(i)) return failure
      } else await ctx.choose(session.options[i])
      return { text: (en ? 'Selected. ' : 'Đã chọn. ') + info }
    })
  }
  if (pending) return voiceTurnForPending(session)
  if (proposal) return { text: en ? 'Choose an option by number or cancel.' : 'Hãy chọn số phương án hoặc nói hủy.' }
  const send = async () => { await ctx.send(text); return answer() }
  return plan ? ask((en ? 'Request to edit your trip. ' : 'Yêu cầu sửa lịch. ') + text, send) : send()
}
