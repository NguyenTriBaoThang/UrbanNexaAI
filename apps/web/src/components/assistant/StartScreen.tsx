import { type CSSProperties, type ReactNode } from 'react'
import type { TripSummary } from '../../api/trips'
import { useTranslation } from '../../i18n'

/** Kinds of outings to start from. The sentence under a photo is the message it sends, word for word. */
const KINDS = [
  { photo: 'hoang-hon', vi: ['Tối hẹn hò', 'Tối nay hai đứa hẹn hò, quán yên tĩnh, dưới 800k'], en: ['Date night', 'A quiet date night for two, under 800k VND'] },
  { photo: 'phin', vi: ['Cà phê thong thả', 'Chiều mai đi cà phê yên tĩnh một mình, ngồi lâu được'], en: ['Slow coffee', 'A quiet cafe on my own tomorrow afternoon, to sit for hours'] },
  { photo: 'bep', vi: ['Ăn đồ địa phương', 'Một ngày ăn đồ địa phương với nhóm bạn, đi xe máy'], en: ['Local food', 'A day of local food with friends, by motorbike'] },
  { photo: 'taodan', vi: ['Cả nhà cùng đi', 'Cuối tuần cả nhà 4 người, có bé nhỏ, tránh leo cầu thang'], en: ['Family day', 'A weekend day for a family of 4 with a small child, no stairs'] },
  { photo: 'post', vi: ['Phố cũ, nhà xưa', '2 ngày xem kiến trúc cũ, đi xe máy'], en: ['Old buildings', 'Two days of old architecture, by motorbike'] },
] as const

/** Before the first message: say it, pick a kind of outing, or go back to a trip. */
export function StartScreen({ composer, notice, trips, busy, name, onAsk, onOpen }: {
  composer: ReactNode
  notice: string
  trips: TripSummary[]
  busy: boolean
  name: (trip: TripSummary) => string
  onAsk: (text: string) => void
  onOpen: (id: number) => void
}) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  return (
    <div className="talk-start">
      <div className="start-ask">
        <h1>{en ? 'What kind of day out do you want?' : 'Hôm nay bạn muốn đi chơi kiểu gì?'}</h1>
        <p>{en ? 'Say it your way. You get itineraries with real places, hours and routes to choose from.' : 'Cứ nói theo ý bạn. Bạn sẽ có lịch với chỗ thật, giờ giấc và đường đi để chọn.'}</p>
        {composer}
        {notice && <p className="ask-note is-bad" role="alert">{notice}</p>}
      </div>
      <ul className="start-kinds" aria-label={en ? 'Kinds of outings' : 'Các kiểu đi chơi'}>
        {KINDS.map(({ photo, [locale]: [title, sentence] }, i) => <li key={photo} style={{ '--i': i } as CSSProperties}>
          <button type="button" disabled={busy} onClick={() => onAsk(sentence)}>
            <span className="start-photo"><img src={`/cinema/${photo}.webp`} alt="" /></span>
            <b>{title}</b>
            <span>{sentence}</span>
          </button>
        </li>)}
      </ul>
      {trips.length > 0 && <section className="start-recent">
        <h2>{en ? 'Your recent trips' : 'Chuyến gần đây'}</h2>
        <ul>{trips.slice(0, 3).map((trip) => <li key={trip.id}><button type="button" disabled={busy} onClick={() => onOpen(trip.id)}>
          {trip.cover_url && <img src={trip.cover_url} alt="" referrerPolicy="no-referrer" onError={(event) => { event.currentTarget.hidden = true }} />}
          <span>{name(trip)}</span>
        </button></li>)}</ul>
      </section>}
    </div>
  )
}
