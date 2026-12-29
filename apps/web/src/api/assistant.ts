import { AUTH_EXPIRED_EVENT, api, logout } from './client'
import { request, type ChatTripSpec, type Itinerary, type Place } from './trips'
import { parseSSE } from '../components/trip/sse'
import { lines, toDraft, turnBody, type AssistantEvent, type Edits, type Failure, type Plan, type Session } from '../components/trip/assistant'

export type Action = { action: 'message' | 'replan'; message: string } | { action: 'edit'; facts: Edits } | { action: 'redo_day'; day: number }
  | { action: 'stay'; stay: number | 'other' | 'none' }

const LOST: Failure = { code: 'offline', vi: 'Mất kết nối giữa chừng. Bạn gửi lại giúp mình nhé.', en: 'The connection was lost. Please send that again.' }
const REFUSED: Record<number, Failure> = {
  401: { code: 'signed_out', vi: 'Phiên đăng nhập đã hết. Bạn đăng nhập lại để tiếp tục chuyến đã lưu.', en: 'Your session has ended. Sign in again to continue with the saved trip.' },
  403: { code: 'forbidden', vi: 'Tài khoản này không dùng được trợ lý lên lịch.', en: 'This account cannot use the trip assistant.' },
  404: { code: 'no_trip', vi: 'Không tìm thấy chuyến đi này.', en: 'This trip was not found.' },
  422: { code: 'refused', vi: 'Tin nhắn hoặc lịch này quá dài hoặc không hợp lệ. Bạn thử viết ngắn hơn nhé.', en: 'This message or itinerary is too long or not valid. Try a shorter one.' },
  429: { code: 'too_fast', vi: 'Bạn gửi hơi nhanh. Chờ khoảng một phút rồi thử lại nhé.', en: 'You are sending too fast. Wait about a minute and try again.' },
}

/** One turn, step by step. Every way it can end reaches `onEvent`, except a stop pressed by the visitor. */
export async function streamTurn(session: Session, action: Action, language: 'vi' | 'en', onEvent: (event: AssistantEvent) => void, signal: AbortSignal, guest: boolean) {
  const fail = (failure: Failure) => onEvent({ type: 'error', ...failure })
  const post = () => fetch(`${api.defaults.baseURL || '/api'}/assistant/messages`, {
    method: 'POST', credentials: 'include', signal, headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...turnBody(session), ...action, language }),
  })
  try {
    let response = await post()
    if (response.status === 401 && guest) {
      // A cookie left from an account signed in long ago is refused, and only the API can remove it. A guest needs none.
      await logout()
      response = await post()
    }
    if (response.status === 401) window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT))
    if (!response.ok || !response.body) return fail(REFUSED[response.status] ?? LOST)
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
    let buffer = ''
    let done = false
    for (;;) {
      const chunk = await reader.read()
      if (chunk.done) break
      const { events, rest } = parseSSE(buffer + chunk.value)
      buffer = rest
      for (const event of events as AssistantEvent[]) {
        if (event.type === 'done') done = true
        onEvent(event)
      }
    }
    if (!done) fail(LOST)
  } catch {
    if (!signal.aborted) fail(LOST)
  }
}

export type SavedTrip = { trip_id: number; version: number; trip: ChatTripSpec; pinned_place_ids: number[]; itinerary: Itinerary; places: Record<string, Place> }
export const saveTrip = (session: Session, plan: Plan) => request<SavedTrip>('/assistant/trips', 'POST', {
  trip_id: session.trip?.id, brief: plan.brief, draft: toDraft(plan.itinerary), conversation: session.trip ? [] : lines(session),
})
