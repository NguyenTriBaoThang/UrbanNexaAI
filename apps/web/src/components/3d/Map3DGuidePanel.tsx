import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Bot, ChevronDown, LoaderCircle, MapPin, RotateCcw, Send, X } from 'lucide-react'
import { api, apiErrorMessage, sendChatMessage } from '../../api/client'
import { Link } from 'react-router-dom'
import { useAuth } from '../../auth'
import { useJourney, useAssistantField, chatContext } from '../../journey'
import { SourceDetails } from '../journey/SourceDetails'
import type { SourceEvidence } from '../../types'
import type { ModelCalibration } from './landmark/types'

type LandmarkContext = { poi_id: string | null; in_pilot: boolean; verified: boolean; description: string | null; notice: string; sources: SourceEvidence[]; experiences: { id: string; name: string; poi_id: string; data_mode: string }[] }

const makeConversationId = () => globalThis.crypto?.randomUUID?.() ?? `map-guide-${Date.now()}`

export function Map3DGuidePanel({ landmark, modelId }: { landmark: ModelCalibration; modelId: string }) {
  const { trip, applyConstraints, toggleExperience } = useJourney()
  const { user } = useAuth()
  const [context, setContext] = useState<LandmarkContext | null>(null)
  const [contextError, setContextError] = useState('')
  const [constraints, setConstraints] = useAssistantField('constraints')
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useAssistantField('busy')
  const [error, setError] = useState('')
  const [conversationId, setConversationId] = useAssistantField('conversationId')
  const [messages, setMessages] = useAssistantField('messages')
  const turns = messages.filter((message) => message.role === 'user')
  const feedRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let active = true
    setContext(null)
    setContextError('')
    api.get<LandmarkContext>(`/journey/landmarks/${encodeURIComponent(modelId)}`, { params: { demo: trip.demo } })
      .then(({ data }) => { if (active) setContext(data) })
      .catch((reason) => { if (active) setContextError(apiErrorMessage(reason)) })
    return () => { active = false }
  }, [modelId, trip.demo])

  useEffect(() => {
    if (feedRef.current) feedRef.current.scrollTop = feedRef.current.scrollHeight
  }, [messages, busy])

  function resetConversation() {
    setConversationId(makeConversationId())
    setConstraints(null)
    setError('')
    setDraft('')
    setMessages([{
      id: 'welcome',
      role: 'assistant',
      text: `Chào bạn! Mình đang cùng bạn xem **${landmark.display_name}**. Bạn muốn tìm hiểu địa điểm này, khám phá trải nghiệm văn hóa hay lên lịch tham quan?`,
    }])
  }

  async function sendMessage(rawText: string) {
    const text = rawText.trim()
    if (!text || busy) return

    setDraft('')
    setError('')
    setMessages((current) => [...current, { id: `user-${Date.now()}`, role: 'user', text }])
    setBusy(true)

    try {
      const planning = chatContext(trip, constraints)
      const result = await sendChatMessage({
        message: text, language: 'vi', prior_user_messages: [], conversation_id: conversationId, model_id: modelId,
        trip_context: { has_planning_context: Boolean(planning), planner_constraints: planning },
      })
      if (result.intent === 'planning' && result.structured_constraints) applyConstraints(result.structured_constraints)
      const reply = result.reply || result.structured_constraints?.clarification_question_vi || 'Bạn cho mình biết thêm thời gian và ngân sách để mình gợi ý phù hợp nhé.'
      setMessages((current) => [...current, { id: `assistant-${Date.now()}`, role: 'assistant', text: reply, assistantMode: result.assistant_mode === 'unavailable' ? undefined : result.assistant_mode }])
    } catch (reason) {
      setError(apiErrorMessage(reason) || 'Chưa kết nối được trợ lý. Bạn thử lại sau nhé.')
    } finally {
      setBusy(false)
    }
  }

  function submitMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void sendMessage(draft)
  }

  if (user && user.role !== 'traveler') return null

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="btn-line on-map map-ask absolute right-4 top-20 z-30"
      >
        <Bot size={18} aria-hidden="true" /> {document.documentElement.lang === 'en' ? 'Ask about this building' : 'Hỏi về công trình này'}
      </button>
    )
  }

  return (
    <aside className="absolute inset-x-3 bottom-3 top-3 z-30 flex max-h-[min(720px,calc(100%-24px))] flex-col overflow-hidden rounded-2xl border border-line bg-sheet text-ink shadow-2xl  sm:inset-y-5 sm:left-auto sm:right-5 sm:w-[370px] sm:max-h-[calc(100%-40px)]" aria-label="Trợ lý khám phá bản đồ 3D">
      <header className="flex items-center gap-3 border-b border-line bg-sheet px-4 py-3.5">
        <div className="relative flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-plate text-plate-ink"><Bot size={21} /></div>
        <div className="min-w-0 flex-1">
          <h2 className="text-sm font-bold text-ink">Trợ lý khám phá</h2>
          <p className="truncate text-xs text-muted">Đang xem {landmark.display_name}</p>
        </div>
        <button type="button" onClick={resetConversation} disabled={busy} className="rounded-lg p-2 text-muted transition hover:bg-paper hover:text-accent" title="Bắt đầu cuộc trò chuyện mới" aria-label="Bắt đầu cuộc trò chuyện mới"><RotateCcw size={15} /></button>
        <button type="button" onClick={() => setOpen(false)} className="rounded-lg p-2 text-muted transition hover:bg-paper hover:text-accent" title="Thu gọn khung chat" aria-label="Thu gọn khung chat"><ChevronDown size={18} /></button>
      </header>

      <div className="border-b border-line bg-paper px-4 py-3">
        <div className="flex items-start gap-2.5">
          <MapPin size={15} className="mt-0.5 shrink-0 text-accent" />
          <div className="min-w-0">
            <p className="text-xs font-semibold text-ink">{landmark.display_name}</p>
            <p className="mt-1 line-clamp-2 text-xs leading-4 text-muted">{context?.description || context?.notice || contextError || 'Đang đối chiếu mô hình với danh mục…'}</p>
            <p className="mt-1.5 font-mono text-xs text-muted">{landmark.latitude.toFixed(4)}, {landmark.longitude.toFixed(4)}</p>
          </div>
        </div>
      </div>

      <div className="space-y-2 border-b border-line px-4 py-3 text-xs">
        <SourceDetails sources={context?.sources || []} />
        {context?.in_pilot && context.poi_id && <Link className="block text-accent underline" to={`/explore?poi_id=${encodeURIComponent(context.poi_id)}`}>Xem trải nghiệm tại địa danh này</Link>}
        {context?.experiences.map((item) => <button key={item.id} type="button" className="block text-left text-accent underline" disabled={trip.selected.length >= 6 && !trip.selected.some((selected) => selected.id === item.id)} onClick={() => toggleExperience({ id: item.id, name: item.name, poiId: item.poi_id })}>
          {trip.selected.some((selected) => selected.id === item.id) ? 'Bỏ chọn' : 'Chọn'}: {item.name}{item.data_mode !== 'real' ? ' (mô phỏng)' : ''}
        </button>)}
        <Link className="block text-accent underline" to="/planner">Kiểm tra lịch trình đã chọn</Link>
      </div>
      <div ref={feedRef} className="min-h-0 flex-1 space-y-3 overflow-y-auto px-3.5 py-4" aria-live="polite">
        {messages.map((message) => (
          <div key={message.id} className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-[13px] leading-5 ${message.role === 'user' ? 'rounded-br-md bg-plate font-medium text-plate-ink' : 'rounded-bl-md border border-line bg-sheet text-ink'}`}>
              {message.role === 'assistant' && <div className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-accent">UrbanNexaAI</div>}
              {message.text.split(/(\*\*[^*]+\*\*)/g).map((part, index) => part.startsWith('**') && part.endsWith('**') ? <strong key={index}>{part.slice(2, -2)}</strong> : part)}
            </div>
          </div>
        ))}
        {busy && <div className="flex items-center gap-2 px-2 text-xs text-muted"><LoaderCircle size={14} className="animate-spin text-accent" /> Đang xem xét yêu cầu…</div>}
      </div>

      {turns.length === 0 && (
        <div className="flex flex-wrap gap-2 border-t border-line px-3.5 py-3">
          {['Kể tôi nghe về địa danh này', 'Gợi ý chuyến đi văn hóa', 'Tôi có 2 giờ để tham quan'].map((suggestion) => (
            <button key={suggestion} type="button" disabled={busy} onClick={() => void sendMessage(suggestion)} className="rounded-md border border-line bg-paper px-2.5 py-1.5 text-xs text-ink transition hover:border-accent hover:bg-paper hover:text-accent disabled:opacity-50">
              {suggestion}
            </button>
          ))}
        </div>
      )}

      <form onSubmit={submitMessage} className="border-t border-line bg-sheet p-3">
        {error && <p className="mb-2 rounded-lg bg-paper px-2.5 py-2 text-xs text-bad">{error}</p>}
        <div className="flex items-end gap-2 rounded-xl border border-line bg-sheet px-2.5 py-2 focus-within:border-accent">
          <textarea value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); event.currentTarget.form?.requestSubmit() } }} rows={1} maxLength={700} placeholder="Hỏi về địa danh hoặc chuyến đi…" aria-label="Tin nhắn cho trợ lý khám phá" className="max-h-24 min-h-8 flex-1 resize-y bg-transparent px-1 py-1.5 text-xs leading-5 text-ink outline-none placeholder:text-muted" />
          <button type="submit" disabled={!draft.trim() || busy} className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-plate text-plate-ink transition hover:bg-plate-deep disabled:cursor-not-allowed disabled:opacity-40" aria-label="Gửi tin nhắn">{busy ? <LoaderCircle size={15} className="animate-spin" /> : <Send size={15} />}</button>
        </div>
        <p className="mt-2 flex items-center justify-between px-1 text-xs text-muted"><span>Enter để gửi, Shift + Enter xuống dòng</span><button type="button" onClick={() => setOpen(false)} className="inline-flex items-center gap-1 hover:text-accent"><X size={10} /> Thu gọn</button></p>
      </form>
    </aside>
  )
}
