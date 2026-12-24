import { useState } from 'react'
import { ImagePlus } from 'lucide-react'
import { Composer, Working } from '../../components/agent'
import { Alert, Button, Card, CardHeader, cx } from '../../components/ui'
import { http, errorMessage } from '../../lib/api'
type Message = { role: 'user' | 'assistant'; content: string }
export type ModelBrief = { reply: string; display_name: string; prompt: string; ready: boolean }
type Props = { images: string[]; reading: boolean; disabled: boolean; placeName: string; onImages: (files: FileList | null) => Promise<void>; onBrief: (brief: ModelBrief) => void; onInvalidate: () => void }
export function MeshyChat({ images, reading, disabled, placeName, onImages, onBrief, onInvalidate }: Props) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  async function send() {
    if (sending || disabled || reading || !input.trim()) return
    const next: Message[] = [...messages, { role: 'user', content: input.trim() }]
    setSending(true); setError(''); onInvalidate()
    try {
      const { data } = await http.post<ModelBrief>('/admin/meshy/chat', { messages: next.slice(-15), images, place_name: placeName }, { timeout: 65000 })
      setMessages([...next, { role: 'assistant', content: data.reply }]); setInput(''); onBrief(data)
    } catch (e) { setError(errorMessage(e)) } finally { setSending(false) }
  }
  return (
    <Card>
      <CardHeader title="Trao đổi với Gemini" description="Gửi ảnh công trình và nói bạn muốn tạo gì. Gemini hỏi thêm rồi soạn bản mô tả cho Meshy."
        actions={messages.length > 0 && <Button size="sm" variant="ghost" disabled={sending || disabled} onClick={() => { setMessages([]); setInput(''); setError(''); onInvalidate() }}>Cuộc trò chuyện mới</Button>} />
      <div className="space-y-4 px-5 pb-5">
        <div role="log" aria-label="Cuộc trò chuyện với Gemini" aria-live="polite" className="max-h-[440px] space-y-3 overflow-y-auto empty:hidden">
          {messages.map((m, i) => <p key={i} className={cx('said', m.role === 'user' && 'is-me')}><span className="sr-only">{m.role === 'user' ? 'Bạn: ' : 'Gemini: '}</span>{m.content}</p>)}
        </div>
        {sending && <Working>Gemini đang xem ảnh và soạn mô tả</Working>}
        {images.length > 0 && <div className="flex flex-wrap gap-2">{images.map((image, i) => <img key={i} src={image} alt={`Ảnh tham chiếu ${i + 1}`} className="h-24 w-28 rounded-lg object-cover" />)}</div>}
        <Composer label="Tin nhắn cho Gemini" value={input} onChange={setInput} onSubmit={() => void send()} busy={sending} disabled={disabled || reading} maxLength={4000} submit="Gửi"
          placeholder="Ví dụ: Tạo mô hình mặt tiền Bưu điện Thành phố, giữ mái vòm và đồng hồ">
          <label className="pick cursor-pointer"><ImagePlus /> {images.length ? 'Đổi ảnh' : 'Thêm ảnh'}<input disabled={sending || disabled} className="sr-only" type="file" multiple accept="image/jpeg,image/png,image/webp" onChange={e => { onInvalidate(); void onImages(e.target.files) }} /></label>
        </Composer>
        {error && <Alert tone="red">{error}</Alert>}
        <p className="text-sm text-slate-500">Tối đa 4 ảnh, mỗi ảnh 5 MB. Khi bấm Gửi, tin nhắn và ảnh được chuyển tới Gemini và tính phí theo tài khoản của bạn. Bước này chưa tạo mô hình. Rời trang là mất cuộc trò chuyện.</p>
      </div>
    </Card>
  )
}
