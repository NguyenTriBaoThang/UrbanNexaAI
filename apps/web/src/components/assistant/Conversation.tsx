import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from '../../i18n'
import type { Place } from '../../api/trips'
import type { Edits, Question, Session, Turn } from '../trip/assistant'
import { kindName, openToday, starsText } from '../trip/place'
import { roomPrice } from '../trip/stopFacts'
import { StepList } from './StepList'
import { Understood } from './Understood'

// When the assistant itself cannot help, the form still can.
const USE_FORM = new Set(['ai_off', 'ai_down', 'ai_busy', 'guest_limit', 'unreadable', 'no_plan', 'no_pool', 'unexpected', 'offline'])

export function Conversation({ session, busy, guest, onSend, onEdit, onConfirm, onShow }: {
  session: Session; busy: boolean; guest: boolean
  onSend: (text: string) => void; onEdit: (edits: Edits) => void; onConfirm: (yes: boolean) => void; onShow: () => void
}) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const latest = session.turns[session.turns.length - 1]
  const lastHeard = session.turns.filter((turn) => turn.facts).pop()
  return (
    <div className="talk-feed" role="log" aria-label={en ? 'Conversation' : 'Cuộc trò chuyện'}>
      {session.turns.map((turn) => {
        const now = turn === latest
        return (
          <article key={turn.id}>
            {turn.user && <p className="ask-me">{turn.user}</p>}
            <StepList turn={turn} live={busy && now} />
            {turn.facts && <Understood facts={turn.facts} brief={session.heard} busy={busy} onEdit={turn === lastHeard ? onEdit : undefined} />}
            {turn.text && <p className="ask-text">{turn.text}</p>}
            {turn.places && <PlaceCards places={turn.places} />}
            {turn.questions && <Questions key={turn.id} questions={turn.questions} disabled={busy || !now} onSend={onSend} />}
            {turn.offered != null && <Offered turn={turn} onShow={now ? onShow : undefined} />}
            {turn.failure && (
              <div className="ask-note is-bad" role="alert">
                <p>{turn.failure[locale]}</p>
                {now && USE_FORM.has(turn.failure.code) && <div className="note-actions">
                  {guest && turn.failure.code === 'guest_limit' && <Link className="btn-mark" to="/login?next=/chat" state={{ from: '/chat' }}>{en ? 'Sign in' : 'Đăng nhập'}</Link>}
                  <Link className="btn-line" to="/planner">{en ? 'Use the planning form' : 'Mở bảng lên lịch'}</Link>
                </div>}
              </div>
            )}
            {turn.stopped && <p className="ask-text is-quiet">{en ? 'You stopped this one.' : 'Bạn đã dừng lượt này.'}</p>}
            {now && session.pending && (
              <div className="note-actions" role="group" aria-label={en ? 'Confirm the change' : 'Xác nhận thay đổi'}>
                <button type="button" className="btn-mark" disabled={busy} onClick={() => onConfirm(true)}>{en ? 'Plan it again' : 'Lập lại lịch'}</button>
                <button type="button" className="btn-line" disabled={busy} onClick={() => onConfirm(false)}>{en ? 'Keep this one' : 'Giữ lịch này'}</button>
              </div>
            )}
          </article>
        )
      })}
    </div>
  )
}

function Offered({ turn, onShow }: { turn: Turn; onShow?: () => void }) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const many = turn.offered! > 1
  return (
    <div className="offered">
      <p className="ask-text">{many ? (en ? 'Two itineraries are ready. Compare them and pick one.' : 'Có hai lịch để chọn. Bạn so rồi chọn một lịch nhé.')
        : (en ? 'Your itinerary is ready. Tell me what to change, stop by stop.' : 'Lịch đã xong. Muốn đổi chặng nào bạn cứ nhắn.')}</p>
      {turn.notes?.map((note) => <p key={note.vi} className="ask-text is-quiet">{note[locale]}</p>)}
      {onShow && <button type="button" className="btn-mark only-narrow" onClick={onShow}>{en ? (many ? 'See both' : 'See itinerary') : (many ? 'Xem hai lịch' : 'Xem lịch')}</button>}
    </div>
  )
}

function Questions({ questions, disabled, onSend }: { questions: Question[]; disabled: boolean; onSend: (text: string) => void }) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const [picked, setPicked] = useState<Record<number, string>>({})
  const one = questions.length === 1
  const answered = questions.flatMap((_, i) => picked[i] ?? [])
  return (
    <div className="ask-card questions">
      {questions.map((question, i) => (
        <fieldset key={question.text} disabled={disabled}>
          <legend>{question.text}</legend>
          <div className="ask-chips">
            {question.options.map((option) => <button key={option} type="button" className="chip" aria-pressed={one ? undefined : picked[i] === option}
              onClick={() => one ? onSend(option) : setPicked((current) => ({ ...current, [i]: option }))}>{option}</button>)}
          </div>
        </fieldset>
      ))}
      {!disabled && <div className="note-actions">
        {!one && <button type="button" className="btn-mark" disabled={!answered.length} onClick={() => onSend(answered.join(', '))}>{en ? 'Send answers' : 'Gửi trả lời'}</button>}
        <button type="button" className="btn-line" onClick={() => onSend(en ? 'Decide for me and plan it.' : 'Bạn cứ đoán giúp rồi lên lịch luôn.')}>{en ? 'Skip, just plan' : 'Bỏ qua, cứ lên lịch'}</button>
      </div>}
    </div>
  )
}

function PlaceCards({ places }: { places: Place[] }) {
  const { locale } = useTranslation()
  return (
    <ul className="ask-places">
      {places.map((place) => {
        const room = place.kind === 'cho-o'
        const hours = room ? [starsText(place, locale), roomPrice(place, locale)].filter(Boolean).join(', ') : openToday(place.open_hours, null, locale, place.hours_known)
        return (
          <li key={place.id}>
            <h3>{place.poi_id ? <Link to={`/places/${place.poi_id}`}>{place.name}</Link> : place.name}</h3>
            <p><span>{kindName(place.kind, locale)}</span>{place.area && <span>{place.area}</span>}{place.trust && <span>{place.trust[locale]}</span>}</p>
            {!!place.reasons?.length && <p>{place.reasons.map((reason) => reason[locale]).join('. ')}</p>}
            {hours && <p>{hours}</p>}
          </li>
        )
      })}
    </ul>
  )
}
