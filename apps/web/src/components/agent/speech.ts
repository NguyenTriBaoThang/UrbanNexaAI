import { Utterance } from '../trip/voiceCapture'
import axios from 'axios'
import { api } from '../../api/client'
import { speechText } from '../trip/voice'

export class VoiceError extends Error {}
export type ReplyVoice = 'gentle' | 'classic'

export function voiceFailure(error: unknown, en: boolean) {
  if (error instanceof VoiceError) return error.message
  if (axios.isAxiosError(error)) {
    if (error.response?.status === 401) return en ? 'Your session expired. Sign in again.' : 'Phiên đăng nhập đã hết. Bạn đăng nhập lại nhé.'
    if (error.response?.status === 429) return en ? 'Voice is busy. Try again shortly.' : 'Máy chủ giọng nói đang bận. Bạn thử lại sau nhé.'
    if (error.response?.status === 503) return en ? 'Local voice unavailable. Check the API voice setup.' : 'Máy chủ chưa sẵn sàng. Kiểm tra cài đặt giọng nói của API.'
    return en ? 'Voice service unreachable. Try typing instead.' : 'Chưa kết nối được giọng nói. Bạn có thể nhập bằng phím.'
  }
  if (error instanceof DOMException) {
    if (error.name === 'NotAllowedError') return en ? 'Allow microphone access in the site settings next to the address bar, then try again.' : 'Bấm biểu tượng cạnh địa chỉ trang, cho phép Micro rồi thử lại.'
    if (error.name === 'NotFoundError' || error.name === 'OverconstrainedError') return en ? 'Microphone not found. Connect a microphone or choose another input.' : 'Không tìm thấy micro. Kết nối micro hoặc chọn lại đầu vào.'
    if (error.name === 'NotReadableError') return en ? 'Microphone busy. Close other recording apps or switch input.' : 'Chưa mở được micro. Đóng ứng dụng đang dùng micro hoặc đổi đầu vào.'
  }
  return en ? 'Check your microphone and use HTTPS or localhost.' : 'Kiểm tra micro và mở trang qua HTTPS hoặc localhost.'
}

// The AudioContext is opened by a click, then reused for playback and subsequent turns.
// Each utterance gets a fresh stream, so no microphone tracks remain open during inference or playback.
export class SpeechSession {
  private controller = new AbortController()
  readonly signal = this.controller.signal
  private context: AudioContext
  private worklet?: Promise<boolean>
  finish?: () => void

  constructor(private en: boolean, private replyVoice: ReplyVoice = 'gentle') {
    this.context = new AudioContext()
    void this.context.resume().catch(() => undefined)
  }

  stop() {
    this.controller.abort()
    if (this.context.state !== 'closed') void this.context.close().catch(() => undefined)
  }

  async listen(deviceId: string, ready: (name: string) => void, meter: (value: number) => void, decoding: () => void) {
    const { context, signal, en } = this
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new VoiceError(en ? 'Open Chat in a browser using HTTPS or localhost.' : 'Mở Chat trên trình duyệt bằng HTTPS hoặc localhost để dùng micro.')
    }
    // Request access from the click. Worklet loading must never prevent a permission prompt.
    const stream = await navigator.mediaDevices.getUserMedia({ audio: {
      channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true,
      ...(deviceId ? { deviceId: { exact: deviceId } } : {}),
    } })
    const release = () => stream.getTracks().forEach(t => t.stop())
    signal.addEventListener('abort', release, { once: true })
    let node: AudioWorkletNode | ScriptProcessorNode | undefined
    let source: MediaStreamAudioSourceNode | undefined
    let pcm: ArrayBuffer
    try {
      signal.throwIfAborted()
      this.worklet ??= context.audioWorklet
        ? context.audioWorklet.addModule(import.meta.env.BASE_URL + 'voice-capture.js').then(() => true, () => false)
        : Promise.resolve(false)
      const worklet = await this.worklet
      signal.throwIfAborted()
      await context.resume()
      signal.throwIfAborted()
      const track = stream.getAudioTracks()[0]
      source = context.createMediaStreamSource(stream)
      // Older WebViews and embedded browsers can block worklet modules.
      node = worklet
        ? new AudioWorkletNode(context, 'voice-capture', { channelCount: 1, channelCountMode: 'explicit' })
        : context.createScriptProcessor(1024, 1, 1)
      source.connect(node).connect(context.destination)
      this.finish = undefined
      pcm = await new Promise<ArrayBuffer>((resolve, reject) => {
        const clip = new Utterance(context.sampleRate)
        let lastMeter = 0
        const timer = window.setTimeout(() => finish(false), 21000)
        const abort = () => finish(false)
        const finish = (ok: boolean) => {
          if (!this.finish) return
          this.finish = undefined
          window.clearTimeout(timer)
          signal.removeEventListener('abort', abort)
          track.removeEventListener('ended', abort)
          const data = ok && clip.pcm()
          if (data) resolve(data)
          else reject(new VoiceError(en ? 'No clear sound. Check mute or select another microphone in Voice settings.' : 'Chưa thu được tiếng rõ. Kiểm tra nút tắt tiếng hoặc đổi micro trong Cài đặt giọng nói.'))
        }
        this.finish = () => finish(true)
        signal.addEventListener('abort', abort, { once: true })
        track.addEventListener('ended', abort, { once: true })
        const frame = (samples: Float32Array) => {
          if (!this.finish) return
          const result = clip.append(samples)
          if (performance.now() - lastMeter > 70) { meter(clip.level); lastMeter = performance.now() }
          if (result !== 'continue') finish(result === 'done')
        }
        if (node && 'port' in node) node.port.onmessage = ({ data }) => frame(data)
        else if (node) node.onaudioprocess = event => frame(event.inputBuffer.getChannelData(0))
        ready(track.label)
      })
    } finally {
      signal.removeEventListener('abort', release)
      release()
      source?.disconnect()
      node?.disconnect()
      if (node && 'port' in node) node.port.close()
      else if (node) node.onaudioprocess = null
    }
    signal.throwIfAborted()
    decoding()
    const { data, headers } = await api.post<{ text: string }>('/assistant/transcribe', pcm, {
      headers: { 'Content-Type': 'application/octet-stream' }, signal, params: { language: en ? 'en' : 'vi' }, timeout: 90000,
    })
    signal.throwIfAborted()
    if (!data.text?.trim()) throw new VoiceError(en ? 'Could not understand the recording. Try a longer sentence in English.' : 'Đã thu âm nhưng chưa nhận rõ lời. Bạn nói lại một câu đầy đủ bằng tiếng Việt nhé.')
    const model = headers['x-speech-model']
    return { text: data.text.trim(), model: model === 'phowhisper-small' ? 'PhoWhisper Small'
      : model === 'phowhisper-base' ? 'PhoWhisper Base' : model === 'whisper-base' ? 'Whisper Base' : '' }
  }

  async say(raw: string) {
    const text = speechText(raw)
    if (!text) return
    const { signal, context, en } = this
    signal.throwIfAborted()
    if (!en) {
      try {
        const { data } = await api.post<ArrayBuffer>('/assistant/speech', { text, voice: this.replyVoice }, { responseType: 'arraybuffer', signal, timeout: 60000 })
        const buffer = await context.decodeAudioData(data)
        signal.throwIfAborted()
        const source = context.createBufferSource()
        source.buffer = buffer
        source.connect(context.destination)
        await new Promise<void>((resolve) => {
          const done = () => { signal.removeEventListener('abort', done); source.disconnect(); resolve() }
          source.onended = done
          signal.addEventListener('abort', done, { once: true })
          source.start()
        })
        return
      } catch (error) {
        signal.throwIfAborted()
        if (!deviceVoice(false)) throw error
      }
    }
    // Only a voice marked as local may read trip information.
    const voice = deviceVoice(en)
    const unavailable = new VoiceError(en ? 'Install an English voice on your device to hear replies.' : 'Máy chưa có giọng đọc tiếng Việt.')
    if (!voice) throw unavailable
    await new Promise<void>((resolve, reject) => {
      const output = new SpeechSynthesisUtterance(text)
      output.voice = voice
      output.lang = voice.lang
      if (this.replyVoice === 'gentle') {
        output.rate = 0.92
        output.volume = 0.86
      }
      const cancel = () => { window.speechSynthesis.cancel(); resolve() }
      signal.addEventListener('abort', cancel, { once: true })
      output.onend = () => { signal.removeEventListener('abort', cancel); resolve() }
      output.onerror = () => { signal.removeEventListener('abort', cancel); reject(unavailable) }
      window.speechSynthesis.speak(output)
    })
  }
}

function deviceVoice(en: boolean) {
  return window.speechSynthesis?.getVoices().find(v => v.localService && v.lang.toLowerCase().startsWith(en ? 'en' : 'vi'))
}
