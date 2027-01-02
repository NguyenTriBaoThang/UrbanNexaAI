import { useEffect, useRef, useState } from 'react'
import { Mic, Settings2, Square, Volume2, X } from 'lucide-react'
import { getChatServiceStatus } from '../../api/client'
import { voiceIntent } from '../trip/voice'
import type { VoiceReply } from '../trip/voiceTurn'
import { SpeechSession, VoiceError, voiceFailure, type ReplyVoice } from './speech'

type Props = {
  en: boolean; busy: boolean; draft: string; max?: number; replay: string
  onDraft: (value: string) => void
  onSpoken?: (text: string) => Promise<VoiceReply>
  context?: unknown
}
type Mode = 'dictate' | 'conversation' | 'read' | 'preview'
const voiceKey = 'urbannexa.replyVoice'
const previewVi = 'Chào bạn, mình cùng khám phá Sài Gòn nhé. Bạn thích đi dạo bên sông, hay ghé một quán cà phê yên tĩnh?'
const previewEn = 'Hello, let’s explore Saigon together. Would you like a walk by the river, or a quiet café?'

function savedVoice(): ReplyVoice {
  try { return localStorage.getItem(voiceKey) === 'classic' ? 'classic' : 'gentle' }
  catch { return 'gentle' }
}

export function useVoice(props: Props) {
  const { en, draft, busy, replay, onSpoken } = props
  const latest = useRef(props)
  latest.current = props
  const active = useRef<SpeechSession | null>(null)
  const [mode, setMode] = useState<Mode | null>(null)
  const [hint, setHint] = useState(false)
  const [provider, setProvider] = useState('')
  const [lastModel, setLastModel] = useState('')
  const [replyVoice, setReplyVoice] = useState<ReplyVoice>(savedVoice)
  const [inputs, setInputs] = useState<MediaDeviceInfo[]>([])
  const [device, setDevice] = useState('')
  const [source, setSource] = useState('')
  const [level, setLevel] = useState(0)
  const [recording, setRecording] = useState(false)
  const [status, setStatus] = useState('')
  const [heard, setHeard] = useState('')
  const [reply, setReply] = useState('')
  const [error, setError] = useState('')
  const working = useRef(false)
  const [completed, setCompleted] = useState<{ resume: () => void } | null>(null)

  useEffect(() => {
    if (!onSpoken) return
    let current = true
    setProvider('')
    getChatServiceStatus().then(({ assistant_mode }) => {
      if (current) setProvider({
        qwen_compatible: en ? 'Qwen3-1.7B · local' : 'Qwen3-1.7B · cục bộ',
        gemini_compatible: en ? 'Gemini · cloud' : 'Gemini · đám mây',
        openai_compatible: en ? 'OpenAI · cloud' : 'OpenAI · đám mây',
        local_fallback: en ? 'Limited mode' : 'Chế độ giới hạn',
        unavailable: en ? 'Chat unavailable' : 'Chat chưa sẵn sàng',
      }[assistant_mode])
    }).catch(() => { if (current) setProvider(en ? 'Provider unknown' : 'Chưa xác định được mô hình') })
    return () => { current = false }
  }, [en, Boolean(onSpoken)])

  useEffect(() => {
    if (!hint || !navigator.mediaDevices?.enumerateDevices) return
    let current = true
    const refresh = () => navigator.mediaDevices.enumerateDevices().then(devices => {
      if (current) setInputs(devices.filter(d => d.kind === 'audioinput' && d.deviceId && d.deviceId !== 'default'))
    }).catch(() => undefined)
    void refresh()
    navigator.mediaDevices.addEventListener('devicechange', refresh)
    return () => { current = false; navigator.mediaDevices.removeEventListener('devicechange', refresh) }
  }, [hint])

  function stop() {
    active.current?.stop()
    active.current = null
    working.current = false
    setMode(null)
    setRecording(false)
    setHint(false)
    setStatus('')
    setHeard('')
    setReply('')
    setError('')
  }

  useEffect(() => {
    stop()
    setLastModel('')
    const hidden = () => { if (document.hidden) stop() }
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') stop() }
    document.addEventListener('visibilitychange', hidden)
    window.addEventListener('pagehide', stop)
    window.addEventListener('keydown', escape)
    window.speechSynthesis?.getVoices()
    return () => {
      document.removeEventListener('visibilitychange', hidden)
      window.removeEventListener('pagehide', stop)
      window.removeEventListener('keydown', escape)
      active.current?.stop()
      active.current = null
    }
  }, [en])
  // A manual action supersedes the utterance, including any approval tied to an old proposal.
  useEffect(() => {
    if (active.current && !working.current) stop()
  }, [busy, props.context, draft])

  // A voice action can change the selected trip and trigger a save. Wait for its committed
  // render so the next utterance sees the new callbacks and the version returned by the API.
  useEffect(() => {
    if (completed && !busy) {
      setCompleted(null)
      completed.resume()
    }
  }, [completed, busy])

  async function start(next: Mode) {
    if (active.current || busy || (next === 'conversation' && draft.trim())) return
    if (next !== 'preview') setHint(false)
    setError('')
    setHeard('')
    setReply('')
    setMode(next)
    let audio: SpeechSession | undefined
    try {
      audio = new SpeechSession(en, replyVoice)
      active.current = audio
      if (next === 'preview') {
        setStatus(en ? 'Voice preview…' : 'Đang nghe thử…')
        await audio.say(en ? previewEn : previewVi)
        return
      }
      if (next === 'read') {
        setStatus(en ? 'Reading aloud…' : 'Đang đọc…')
        await audio.say(replay)
        return
      }
      let approval: VoiceReply['approve']
      let expires = 0
      while (!audio.signal.aborted) {
        setStatus(en ? 'Opening microphone…' : 'Đang mở micro…')
        const { text, model } = await audio.listen(device,
          name => {
            setSource(name)
            setLevel(0)
            setRecording(true)
            setStatus(en ? 'Listening… Speak now.' : 'Đang nghe… Bạn nói đi nhé.')
          },
          setLevel,
          () => {
            setRecording(false)
            setStatus(en ? 'Transcribing…' : 'Đang nhận dạng giọng nói…')
          },
        )
        audio.signal.throwIfAborted()
        setLastModel(model)
        const current = latest.current
        if (current.busy) return
        if (next === 'dictate') {
          const value = [current.draft.trimEnd(), text].filter(Boolean).join(' ')
          if (value.length > (current.max ?? 2000)) throw new VoiceError(en ? 'Message too long. Shorten the draft.' : 'Tin nhắn quá dài. Bạn rút ngắn bản nháp nhé.')
          current.onDraft(value)
          return
        }
        const intent = voiceIntent(text)
        if (intent.kind === 'stop' || !current.onSpoken) return
        setHeard(text)
        setReply('')
        setStatus(en ? 'Checking your trip…' : 'Đang xem lịch trình…')
        working.current = true
        let response: VoiceReply
        if (approval && expires > Date.now()) {
          if (intent.kind === 'confirm') response = await approval()
          else if (intent.kind === 'cancel') response = await current.onSpoken(text)
          else response = { text: en ? 'No confirmation heard. Request cancelled.' : 'Chưa nghe rõ xác nhận. Đã hủy yêu cầu thoại.' }
        } else response = await current.onSpoken(text)
        audio.signal.throwIfAborted()
        await new Promise<void>(resume => setCompleted({ resume }))
        audio.signal.throwIfAborted()
        working.current = false
        if (!response.text || latest.current.busy) return
        approval = response.approve
        setReply(response.text)
        setStatus(en ? 'Reading aloud…' : 'Đang đọc…')
        await audio.say(response.text)
        audio.signal.throwIfAborted()
        expires = Date.now() + 60000
      }
    } catch (e) {
      if (!audio?.signal.aborted) setError(voiceFailure(e, en))
    } finally {
      if (active.current === (audio ?? null)) {
        audio?.stop()
        active.current = null
        working.current = false
        setMode(null)
        setRecording(false)
        setStatus('')
      }
    }
  }

  const end = en ? 'Stop voice' : 'Tắt giọng nói'
  const chat = onSpoken && !draft.trim()
  const settings = en ? 'Voice settings' : 'Cài đặt giọng nói'
  const dictate = en ? 'Dictate into draft' : 'Nhập vào bản nháp'
  const previewing = mode === 'preview'
  const controls = <div className="voice-tools" data-active={mode || undefined}>
    <div className="voice-actions">
      {mode ? <button type="button" className="voice-end" onClick={stop}><Square size={14} aria-hidden="true" />{end}</button> : <>
        <button type="button" className="voice-start" disabled={busy} onClick={() => void start(chat ? 'conversation' : 'dictate')}>
          <Mic size={16} aria-hidden="true" />{chat ? (en ? 'Talk to AI' : 'Nói với AI') : (en ? 'Dictate' : 'Đọc để nhập')}
        </button>
        <button type="button" aria-expanded={hint} aria-label={settings} title={settings} onClick={() => setHint(!hint)}><Settings2 size={17} aria-hidden="true" /></button>
        {replay && <button type="button" disabled={busy} onClick={() => void start('read')} aria-label={en ? 'Read last reply aloud' : 'Đọc lại phản hồi'} title={en ? 'Read aloud' : 'Đọc lại'}><Volume2 size={17} aria-hidden="true" /></button>}
      </>}
      <span role="status">{status}</span>
    </div>
    {recording && <div className="voice-input">
      <meter min="0" max="1" value={level} aria-label={en ? 'Microphone level' : 'Âm lượng micro'} />
      <span title={source}>{source || (en ? 'Microphone' : 'Micro')}</span>
    </div>}
    {!mode && chat && <small className="voice-caption">{en ? 'Voice chat auto-sends text' : 'Tự gửi sau khi nói'} · {provider || (en ? 'Admin settings' : 'Theo Admin')}</small>}
    {hint && <div className="voice-help">
      <div className="voice-picker">
        <label>{en ? 'Voice' : 'Giọng đọc'}
          <select value={replyVoice} disabled={previewing} onChange={e => {
            const selected = e.target.value === 'classic' ? 'classic' : 'gentle'
            setReplyVoice(selected)
            try { localStorage.setItem(voiceKey, selected) } catch { /* Available for this session. */ }
          }}>
            <option value="gentle">{en ? 'Gentle' : 'Êm dịu'}</option>
            <option value="classic">{en ? 'Original' : 'Giọng cũ'}</option>
          </select>
        </label>
        <button type="button" disabled={busy} onClick={() => previewing ? active.current?.stop() : void start('preview')}>
          {previewing ? <Square size={14} aria-hidden="true" /> : <Volume2 size={16} aria-hidden="true" />}
          {previewing ? (en ? 'Stop' : 'Dừng') : (en ? 'Preview' : 'Nghe thử')}
        </button>
      </div>
      <label>{en ? 'Microphone' : 'Micro'}
        <select value={device} onChange={e => setDevice(e.target.value)}>
          <option value="">{en ? 'System default' : 'Mặc định của máy'}</option>
          {inputs.map((input, i) => <option key={input.deviceId} value={input.deviceId}>{input.label || 'Micro ' + (i + 1)}</option>)}
        </select>
      </label>
      <p>{en ? 'Allow mic access to list inputs. UrbanNexaAI processes audio on its server.' : 'Cho phép dùng micro để chọn thiết bị. Máy chủ UrbanNexaAI xử lý âm thanh.'}</p>
      {lastModel && <p>{en ? 'Last recording transcribed by' : 'Mô hình nhận dạng lượt vừa rồi'} · <strong>{lastModel}</strong></p>}
      {onSpoken && <p>{en ? 'Start with an empty draft. Speak English, pause to send and say “stop listening” to end.' : 'Để trống ô nhập, nói tiếng Việt rồi ngừng một nhịp để gửi. Nói “Dừng trò chuyện” để kết thúc.'}</p>}
      {chat && <button type="button" className="chip" disabled={busy || previewing} onClick={() => void start('dictate')}>{dictate}</button>}
    </div>}
    {(heard || reply || error) && <div className="voice-transcript">
      {!mode && <button type="button" aria-label={en ? 'Dismiss' : 'Đóng'} onClick={stop}><X size={16} aria-hidden="true" /></button>}
      {heard && <p><b>{en ? 'You' : 'Bạn'}</b> · {heard}</p>}
      {reply && <p>{reply}</p>}
      {error && <p role="alert">{error}</p>}
    </div>}
  </div>
  const capture = recording ? {
    finish: () => active.current?.finish?.(),
    label: mode === 'dictate' ? (en ? 'Done' : 'Xong') : (en ? 'Send now' : 'Gửi ngay'),
  } : undefined
  return { controls, capture, stop, active: !!mode, end }
}
